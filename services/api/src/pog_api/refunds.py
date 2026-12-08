"""Normal project reconciliation and MockHKD claims on the accepted local V2 contracts."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import Depends
from pydantic import Field
from sqlalchemy import or_, select
from web3 import Web3

from .a2 import (
    IdempotencyHeader, _guard_nonce_family, _must_match, _operation, _project, _queue,
    _replay_resource, _require_gateway, _scoped_payload,
)
from .errors import APIError
from .idempotency import validate_idempotency_key
from .models import DeploymentInstance, Operation, OperationStep
from .payment_models import PaymentResource
from .schemas import SubmitSignedRequest
from .tail_confirmation import ZERO, bundle_key, hx
from .typed_data import HUMAN_FIELDS, human_intent_typed, recover

REGISTRY = "PoGRegistryV2"
ESCROW = "ProcurementEscrowV2"
CLOSE_PROJECT = 4
STATES = ("active", "closing", "refundable", "closed")
CLOSE_REQUEST = "project.refund.request"
PENDING = ("awaiting_authorization", "queued", "submitted", "requires_attention")
CLOSE_REASONS = {
    "refund_procurements_open": "Resolve all outstanding procurements and reserved funds before requesting closure",
    "refund_project_operations_pending": "Wait for pending or unreconciled project operations before requesting closure",
    "refund_funding_unreconciled": "Complete funding reconciliation and donate any unused project credits before requesting closure",
}

ACTIONS = {
    "request": (CLOSE_REQUEST, "ProjectClosingRequested", REGISTRY, "requestClosing"),
    "approve": ("project.refund.approve", "HumanApprovalSubmitted", ESCROW, "submitCloseApproval"),
    "execute": ("project.refund.execute", "RefundSnapshot", ESCROW, "executeClose"),
    "claim": ("project.refund.claim", "RefundClaimed", ESCROW, "claimRefund"),
}
REFUND_TARGETS = {kind: target for kind, _, target, _ in ACTIONS.values()}


class RefundAction(SubmitSignedRequest):
    expected_terms_hash: str | None = Field(
        default=None, alias="expectedTermsHash", pattern=r"^0x[0-9a-f]{64}$"
    )


def _pending_project_operation(session, ns, project, *, kind=None, exclude=None):
    query = select(Operation.id).join(OperationStep).where(
        Operation.namespace_id == ns.id,
        Operation.status.in_(PENDING),
        OperationStep.detail["projectUuid"].astext == str(project.id),
    )
    if kind is not None:
        query = query.where(OperationStep.kind == kind)
    if exclude is not None:
        query = query.where(Operation.id != exclude)
    return session.scalar(query.limit(1))


def require_no_pending_close(session, ns, project):
    """Called under the same namespace lock as the close queue."""
    if _pending_project_operation(session, ns, project, kind=CLOSE_REQUEST):
        raise APIError(409, "project_close_pending", "Wait for the queued project close request before adding work")


def _request_block_reason(session, ns, project, *, unresolved, reserved, exclude=None):
    if unresolved or reserved:
        return "refund_procurements_open"
    if _pending_project_operation(session, ns, project, exclude=exclude):
        return "refund_project_operations_pending"
    funding_waits = session.scalar(select(PaymentResource.id).where(
        PaymentResource.namespace_id == ns.id,
        PaymentResource.project_id == project.id,
        PaymentResource.kind == "funding",
        or_(
            PaymentResource.status.in_(("queued", "held", "chain_submitted", "chain_confirmed", "requires_attention")),
            (PaymentResource.status == "reconciled")
            & (PaymentResource.allocated_atomic < PaymentResource.amount_atomic),
        ),
    ).limit(1))
    return "refund_funding_unreconciled" if funding_waits else None


def validate_close_request(session, ns, chain, step, operation):
    try:
        project_id = UUID(step.detail["projectUuid"])
    except (KeyError, TypeError, ValueError) as exc:
        raise APIError(409, "refund_project_binding_missing", "Queued close request has no valid project") from exc
    project = _project(session, ns, project_id)
    if step.detail.get("args") != [project.business_id] or operation.result_resource_id != project.id:
        raise APIError(409, "refund_project_binding_changed", "Queued close target differs from the project")
    block = chain.w3.eth.block_number
    block_hash, _ = chain.block_identity(block)
    view = chain.call(REGISTRY, "getProject", project.business_id, block_identifier=block)
    ledger = chain.call(ESCROW, "getLedger", project.business_id, block_identifier=block)
    if not chain.canonical(block, block_hash):
        raise APIError(503, "refund_snapshot_changed", "Local chain changed while checking project closure")
    if int(view[7]) != 0:
        raise APIError(409, "refund_action_unavailable", "Project must be active to request closure")
    reason = _request_block_reason(session, ns, project, unresolved=int(view[8]), reserved=int(ledger[2]), exclude=operation.id)
    if reason:
        raise APIError(409, reason, CLOSE_REASONS[reason])


def _refund_pool(ledger) -> int:
    return int(ledger[1]) - (int(ledger[3]) - int(ledger[4])) - int(ledger[5])


def _approval_fields(project, chain, terms_hash, *, nonce=0, deadline=0):
    return [
        project.business_id, CLOSE_PROJECT, terms_hash, ZERO, chain.roles["humanApprover"],
        nonce, deadline, 1,
    ]


def _read(chain, session, ns, project, principal):
    block = chain.w3.eth.block_number
    block_hash, _ = chain.block_identity(block)
    project_id = project.business_id
    approver = chain.roles["humanApprover"]

    def call(contract, method, *args):
        return chain.call(contract, method, *args, block_identifier=block)

    view = call(REGISTRY, "getProject", project_id)
    ledger = call(ESCROW, "getLedger", project_id)
    state, unresolved = STATES[int(view[7])], int(view[8])
    fixed_policy = (
        int(view[5]) == int(view[6]) == int(ledger[9]) == int(ledger[10]) == 1
        and hx(view[1]) == hx(chain.roles["foundation"])
        and hx(view[2]) == hx(chain.roles["recipient"])
        and hx(view[3]) == hx(chain.contract_address("MockHKD"))
        and call(ESCROW, "isApprover", project_id, approver)
    )
    terms = hx(call(ESCROW, "closeTermsHash", project_id)) if state == "closing" and not unresolved and not ledger[2] else None
    vote = int(call(ESCROW, "voteDeadline", bundle_key(_approval_fields(project, chain, terms)), approver)) if terms else 0
    timestamp = int(chain.w3.eth.get_block(block)["timestamp"])
    live_vote = vote != 0 and vote >= timestamp

    donor = None
    credit, claimed, entitlement = 0, False, 0
    if principal.role == "donor":
        donor = Web3.to_checksum_address(principal.wallet_address)
        credit = int(call(ESCROW, "donorCredit", project_id, donor))
        claimed = bool(call(ESCROW, "refundClaimed", project_id, donor))
        entitlement = int(call(ESCROW, "refundEntitlement", project_id, donor)) if ledger[11] else 0

    if not chain.canonical(block, block_hash):
        raise APIError(503, "refund_snapshot_changed", "Local chain changed while reading this project")
    owns = principal.role == "foundation" and project.foundation_user_id == principal.user_id and hx(principal.wallet_address) == hx(chain.roles["foundation"])
    approves = principal.role == "human_approver" and project.human_approver_user_id == principal.user_id and hx(principal.wallet_address) == hx(approver)
    request_block = None
    if owns and fixed_policy and state == "active":
        request_block = _request_block_reason(session, ns, project, unresolved=unresolved, reserved=int(ledger[2]))
    return {
        "projectId": str(project.id), "businessId": project_id, "state": state,
        "unresolvedProcurements": unresolved, "reservedAtomic": str(ledger[2]),
        "refundPoolAtomic": str(ledger[6] if ledger[11] else _refund_pool(ledger)),
        "refundSnapshotted": bool(ledger[11]), "closeTermsHash": terms,
        "donorRefundAtomic": str(entitlement) if donor else None,
        "donorClaimed": claimed if donor else None,
        "blockNumber": block, "blockHash": block_hash, "demoOnly": True,
        "requestBlockReason": request_block,
        "canRequest": bool(owns and fixed_policy and state == "active" and not request_block),
        "canApprove": bool(approves and fixed_policy and terms and not live_vote),
        "canExecute": bool(owns and fixed_policy and terms and live_vote),
        "canClaim": bool(donor and credit > 0 and not claimed and state == "refundable"),
    }


def install_refund_routes(app, *, get_session, current_principal, namespace, gateway, gateway_error, settings):
    def session_project(session, project_id):
        if not (settings.full_demo_enabled and settings.demo_signing_enabled):
            raise APIError(403, "demo_refunds_disabled", "MockHKD refunds require explicit local full-demo mode")
        chain = _require_gateway(gateway, gateway_error)
        ns = namespace(session, for_chain=True)
        session.get(DeploymentInstance, ns.id, with_for_update=True)
        project = _project(session, ns, project_id)
        if project.chain_status in {"off_chain_draft", "create_queued"}:
            raise APIError(409, "refund_project_not_registered", "Project registration is not confirmed")
        return chain, ns, project

    @app.get("/v2/projects/{project_id}/refund", tags=["simulation"])
    def refund_state(project_id: UUID, principal=Depends(current_principal), session=Depends(get_session)):
        with session.begin():
            chain, ns, project = session_project(session, project_id)
            if principal.role != "donor" and principal.user_id not in {
                project.foundation_user_id, project.recipient_user_id, project.human_approver_user_id,
            }:
                raise APIError(403, "project_forbidden", "Project is outside principal scope")
            return _read(chain, session, ns, project, principal)

    @app.post("/v2/projects/{project_id}/refund/{action}", tags=["simulation"], status_code=202)
    def refund_action(
        project_id: UUID, action: Literal["request", "approve", "execute", "claim"], body: RefundAction,
        principal=Depends(current_principal), session=Depends(get_session), idempotency_key: IdempotencyHeader = None,
    ):
        key = validate_idempotency_key(idempotency_key)
        kind, event, _, _ = ACTIONS[action]
        with session.begin():
            chain, ns, project = session_project(session, project_id)
            if action == "claim":
                if principal.role != "donor" or hx(principal.wallet_address) not in {
                    hx(chain.roles["donorA"]), hx(chain.roles["donorB"]),
                }:
                    raise APIError(403, "role_forbidden", "Only an original local demo Donor may claim")
            else:
                role, owner_id, manifest_role = (
                    ("human_approver", project.human_approver_user_id, "humanApprover") if action == "approve"
                    else ("foundation", project.foundation_user_id, "foundation")
                )
                if principal.role != role or principal.user_id != owner_id:
                    raise APIError(403, "role_forbidden", "Only the designated project role may perform this action")
                _must_match(principal.wallet_address, chain.roles[manifest_role], manifest_role)
            if (action == "approve") != (body.expected_terms_hash is not None):
                raise APIError(422, "refund_terms_required", "Only a close approval must include reviewed terms")
            payload = body.model_dump(mode="json", by_alias=True)
            prior = _replay_resource(session, ns, principal, key, kind, payload, project)
            if prior is not None:
                return {"operation": _operation(prior, True)}
            state = _read(chain, session, ns, project, principal)
            if action == "request" and state["requestBlockReason"]:
                reason = state["requestBlockReason"]
                raise APIError(409, reason, CLOSE_REASONS[reason])
            allowed_key = "can" + action.capitalize()
            if not state[allowed_key]:
                raise APIError(409, "refund_action_unavailable", "Current project state or role does not permit this refund action")

            detail = {
                "action": kind, "caller": principal.wallet_address, "args": [project.business_id],
                "expectedEvent": event, "projectUuid": str(project.id),
                "fullDemoPolicyRequired": action != "claim",
            }
            if action == "claim":
                detail["expectedRefundAtomic"] = state["donorRefundAtomic"]
            if action == "approve":
                if body.expected_terms_hash != state["closeTermsHash"]:
                    raise APIError(409, "refund_terms_changed", "Review the latest close terms before approving")
                escrow = chain.contract_address(ESCROW)
                signer = Web3.to_checksum_address(principal.wallet_address)
                nonce = int(chain.call(ESCROW, "humanNonces", signer))
                _guard_nonce_family(session, ns, principal, chain, escrow, "reserve", nonce)
                deadline = chain.latest_timestamp() + settings.signing_ttl_seconds
                fields = _approval_fields(project, chain, body.expected_terms_hash, nonce=nonce, deadline=deadline)
                typed = human_intent_typed(dict(zip((item["name"] for item in HUMAN_FIELDS), fields)), 31337, escrow)
                signature = chain.sign_typed_data(signer, typed)
                if hx(recover(typed, signature)) != hx(signer):
                    raise APIError(503, "refund_signer_unavailable", "Local approval signer could not be verified")
                detail["signerNonce"] = str(nonce)
                detail["args"] += [fields, signature]

            operation, replayed = _queue(
                session, ns=ns, principal=principal, key=key, kind=kind,
                payload=_scoped_payload(project, payload), resource_type="project",
                resource_id=project.id, steps=[detail],
            )
        return {"operation": _operation(operation, replayed)}


def validate_refund_confirmation(chain, detail, tx, receipt, event):
    kind, args, ev = detail["action"], detail["args"], event["args"]
    project_id = args[0]
    block = int(receipt["blockNumber"])
    raw = chain.w3.eth.get_transaction(tx.tx_hash)
    if not (
        hx(raw["input"]) == hx(tx.calldata) and int(raw["nonce"]) == int(tx.evm_nonce_text)
        and int(raw["value"]) == int(tx.value_text) == 0 and int(raw["chainId"]) == 31337
        and hx(event["blockHash"]) == hx(receipt["blockHash"]) and int(event["blockNumber"]) == block
    ):
        raise ValueError("Canonical refund envelope differs from queued transaction")

    def call(contract, method, *args):
        return chain.call(contract, method, *args, block_identifier=block)

    view = call(REGISTRY, "getProject", project_id)
    if kind == "project.refund.request":
        valid = hx(ev["projectId"]) == hx(project_id) and int(view[7]) == 1 and hx(view[1]) == hx(detail["caller"])
    elif kind == "project.refund.approve":
        intent = args[1]
        key = bundle_key(intent)
        valid = (
            hx(ev["targetId"]) == hx(project_id) and hx(ev["bundleKey"]) == hx(key)
            and int(ev["action"]) == CLOSE_PROJECT and hx(ev["signer"]) == hx(intent[4])
            and hx(ev["signer"]) == hx(detail["caller"]) == hx(chain.roles["humanApprover"])
            and int(ev["deadline"]) == int(intent[6]) and int(intent[7]) == int(view[5]) == 1
            and int(view[7]) == 1 and hx(intent[2]) == hx(call(ESCROW, "closeTermsHash", project_id))
            and int(call(ESCROW, "voteDeadline", key, ev["signer"])) == int(intent[6])
        )
    elif kind == "project.refund.execute":
        ledger = call(ESCROW, "getLedger", project_id)
        valid = (
            hx(ev["projectId"]) == hx(project_id) and int(ev["refundPool"]) == int(ledger[6])
            and int(ev["deposits"]) == int(ledger[1]) and ledger[11]
            and int(view[7]) == (2 if int(ledger[6]) else 3)
        )
    else:
        donor = Web3.to_checksum_address(detail["caller"])
        amount = int(detail["expectedRefundAtomic"])
        _, transfers = chain.receipt_with_events(tx.tx_hash, "Transfer")
        matching = [
            record for record in transfers if hx(record["address"]) == hx(chain.contract_address("MockHKD"))
            and hx(record["args"]["from"]) == hx(chain.contract_address(ESCROW))
            and hx(record["args"]["to"]) == hx(donor) and int(record["args"]["value"]) == amount
        ]
        valid = (
            hx(ev["projectId"]) == hx(project_id) and hx(ev["donor"]) == hx(donor)
            and int(ev["amount"]) == int(call(ESCROW, "refundEntitlement", project_id, donor)) == amount
            and call(ESCROW, "refundClaimed", project_id, donor)
            and len(matching) == int(amount > 0)
        )
    if not valid:
        raise ValueError("Canonical refund event or getter differs from queued intent")

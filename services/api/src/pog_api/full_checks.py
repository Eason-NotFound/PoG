"""Fresh payment source guards shared by HTTP and pre-broadcast workers."""
import hashlib
import json
from uuid import UUID
from eth_utils import keccak
from sqlalchemy import or_, select, text
from web3 import Web3
from .chain import ChainUnavailable
from .errors import APIError
from .models import Procurement, Project, SigningRequest
from .payment_models import PaymentResource, PaymentEvidence
from .payment_domain import assert_resource_canonical, canonical_evidence_bytes
from .tail_signing import hex32


def require_initial_demo_policy(gate, project):
    """Only the pinned independent approval policy is supported in the local full demo."""
    escrow = "ProcurementEscrowV2"
    role_wallets = gate.roles
    human = role_wallets["humanApprover"]
    try:
        view = gate.call("PoGRegistryV2", "getProject", project.business_id)
        ledger = gate.call(escrow, "getLedger", project.business_id)
        is_approver = gate.call(escrow, "isApprover", project.business_id, human)
    except ChainUnavailable as exc:
        raise APIError(503, "chain_unavailable", "Cannot verify the local approval policy") from exc

    if not (
        len({human.lower(), role_wallets["foundation"].lower(),
             role_wallets["recipient"].lower(), role_wallets["aiSigner"].lower()}) == 4
        and view[1].lower() == project.foundation_wallet.lower() == role_wallets["foundation"].lower()
        and view[2].lower() == project.recipient_wallet.lower() == role_wallets["recipient"].lower()
        and view[3].lower() == ledger[0].lower() == gate.contract_address("MockHKD").lower()
        and view[5] == ledger[9] == 1 and view[6] == ledger[10] == 1
        and is_approver is True
    ):
        raise APIError(409, "demo_policy_changed", "The local demo requires its original independent approval policy")


def require_unique_demo_invoice(session, procurement, invoice_hash, *, reserve_identity=False):
    """Protect exact-byte identity across procurements in a demo instance."""
    commitment = invoice_hash.lower().removeprefix("0x")
    if reserve_identity:
        label = f"pog-invoice:{procurement.namespace_id}:{commitment}".encode()
        lock_key = int.from_bytes(hashlib.sha256(label).digest()[:8], "big", signed=True)
        session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})

    # The selected source survives canonical projection resets; older A2
    # records only carry the projected invoice hash. Reserve the identity even
    # for an ambiguous queue rather than automatically reusing it.
    original_invoice = Procurement.source_versions_json["bindings"]["invoiceDocumentVersionId"]["hash"].astext
    duplicate = session.scalar(select(Procurement.id).where(
        Procurement.namespace_id == procurement.namespace_id,
        Procurement.id != procurement.id,
        or_(Procurement.invoice_hash == "0x" + commitment, original_invoice == commitment),
    ).limit(1))
    if duplicate is not None:
        raise APIError(409, "duplicate_invoice", "These invoice bytes are already registered to another procurement")


def validate_settlement_sources(session, ns, proc, project, gate, *, recorded=False):
    rows = session.scalars(select(PaymentResource).where(PaymentResource.namespace_id==ns.id,
        PaymentResource.procurement_id==proc.id,PaymentResource.kind.in_(("redemption","supplier_payment"))).with_for_update()).all()
    resources={r.kind:r for r in rows}
    if set(resources)!={"redemption","supplier_payment"}:
        raise APIError(409,"payment_reconciliation_required","Both reconciled payment resources are required")
    for r in rows:
        assert_resource_canonical(session,ns,r,gate)
        if r.project_id!=project.id or r.actor_user_id!=project.foundation_user_id:
            raise APIError(409,"payment_source_changed","Payment parties differ from procurement")
    evidence={e.kind:e for e in session.scalars(select(PaymentEvidence).where(
        PaymentEvidence.namespace_id==ns.id,PaymentEvidence.procurement_id==proc.id))}
    if set(evidence)!={"conversion","supplier_payment"}:
        raise APIError(409,"payment_evidence_required","Both immutable payment evidence artifacts are required")
    hashes=[]
    redemption=resources["redemption"]
    for kind in ("conversion","supplier_payment"):
        e=evidence[kind]
        r=redemption if kind=="conversion" else resources["supplier_payment"]
        try:
            m=json.loads(e.canonical_bytes)
            valid=(canonical_evidence_bytes(m)==e.canonical_bytes
                and hashlib.sha256(e.canonical_bytes).hexdigest()==e.sha256_hex
                and keccak(e.canonical_bytes).hex()==e.keccak256_hex and e.resource_id==r.id
                and m["procurementId"]==str(proc.id) and m["invoiceDocumentVersionId"]==str(r.invoice_version_id)
                and m["redemptionResourceId"]==str(redemption.id) and m["redemptionProof"]==redemption.chain_proof
                and m["releaseProof"]==redemption.source_material["releaseProof"]
                and m["amountAtomic"]==str(int(proc.invoice_amount_atomic)) and m["invoiceHash"]==proc.invoice_hash)
        except (KeyError,ValueError,TypeError):
            valid=False
        if not valid:
            raise APIError(409,"payment_evidence_invalid","Original evidence differs from reconciled sources")
        hashes.append("0x"+e.keccak256_hex)
    if recorded:
        view=gate.call("PoGRegistryV2","getProcurement",proc.business_id)
        if [hex32(view[16]),hex32(view[17])]!=hashes:
            raise APIError(409,"payment_evidence_invalid","Recorded evidence differs from original bytes")
    return hashes


def validate_demo_policy_step(session, ns, step, gate):
    try:
        project = session.get(Project, UUID(step.detail["projectUuid"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise APIError(409, "demo_policy_changed", "Queued project scope is unavailable") from exc
    if project is None or project.namespace_id != ns.id:
        raise APIError(409, "demo_policy_changed", "Queued project does not match this deployment")
    require_initial_demo_policy(gate, project)


def validate_tail_step(session,ns,step,operation,gate):
    from .a2 import validate_original_sources, _validate_signing_fresh
    action=step.detail["action"]
    validate_demo_policy_step(session, ns, step, gate)
    try:
        proc=session.get(Procurement,UUID(step.detail["procurementUuid"]))
        project=session.get(Project,proc.project_id)
    except (KeyError,ValueError,TypeError,AttributeError):
        raise APIError(409,"signing_material_stale","Original queued procurement is unproven")
    if proc.namespace_id!=ns.id or project.namespace_id!=ns.id:
        raise APIError(409,"signing_material_stale","Queued namespace changed")
    validate_original_sources(session,proc)
    if action in {"approval.release", "release.execute"}:
        require_unique_demo_invoice(session, proc, proc.invoice_hash)
    if action in {"assessment.ai_final","approval.release","approval.settlement"}:
        requests=session.scalars(select(SigningRequest).where(SigningRequest.submitted_operation_id==operation.id)).all()
        if len(requests)!=1:
            raise APIError(409,"signing_material_stale","Original queued signing request is not unique")
        request=requests[0]
        if request.procurement_id!=proc.id or request.namespace_id!=ns.id:
            raise APIError(409,"signing_material_stale","Queued signing target changed")
        validate_original_sources(session,proc,request.context_json.get("sourceVersionIds"))
        _validate_signing_fresh(gate,request,proc,project)
    if action in {"approval.settlement","settlement.execute","procurement.settlement"}:
        hashes=validate_settlement_sources(session,ns,proc,project,gate,recorded=action!="procurement.settlement")
        if action=="procurement.settlement" and step.detail["args"]!=[proc.business_id,*hashes]:
            raise APIError(409,"payment_evidence_invalid","Queued hashes differ from original bytes")
    if action in {"release.execute","settlement.execute"}:
        method="executeRelease" if action=="release.execute" else "executeSettlementConfirmation"
        try:
            getattr(gate.contracts["ProcurementEscrowV2"].functions,method)(proc.business_id).call(
                {"from":Web3.to_checksum_address(step.detail["caller"])})
        except Exception as exc:
            from .chain import ChainUnavailable
            from requests.exceptions import RequestException
            if isinstance(exc,(ChainUnavailable,RequestException,TimeoutError,ConnectionError)):
                raise
            raise APIError(409,"human_approval_not_current","Current terms or live human threshold do not permit execution") from exc

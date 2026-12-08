"""Defense checks on real PostgreSQL with the existing connection-free chain fake."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from _route_helpers import auth, route_env
from pog_api.app import create_app
from pog_api.models import Document, DocumentVersion, Procurement
from pog_api.worker import ChainWorker


def invoice_body(env, procurement_index, fingerprint=None):
    procurement_id = env.procurements[procurement_index].id
    if procurement_index == 0:
        versions = env.documents
    else:
        versions = {}
        with env.session_factory() as session, session.begin():
            for category in ("invoice", "goods_evidence"):
                old = env.documents[category]
                document = Document(
                    namespace_id=env.namespace_id,
                    procurement_id=procurement_id,
                    category=category,
                    owner_user_id=old.uploaded_by_user_id,
                )
                session.add(document)
                session.flush()
                version = DocumentVersion(
                    document_id=document.id,
                    version=1,
                    original_filename=old.original_filename,
                    content_type=old.content_type,
                    size_bytes=old.size_bytes,
                    sha256_hex=old.sha256_hex,
                    keccak256_hex=(fingerprint or old.keccak256_hex) if category == "invoice" else old.keccak256_hex,
                    storage_key=f"fake-route/{uuid4()}.pdf",
                    uploaded_by_user_id=old.uploaded_by_user_id,
                    referenced=False,
                )
                session.add(version)
                session.flush()
                versions[category] = version
    return {
        "invoiceDocumentVersionId": str(versions["invoice"].id),
        "goodsDocumentVersionId": str(versions["goods_evidence"].id),
        "invoiceAmountAtomic": "50000000",
    }


def test_full_demo_registers_same_invoice_once_across_concurrent_procurements(route_env):
    env = route_env
    env.states(procurement="reserved", chain_enum=4)
    bodies = (invoice_body(env, 0), invoice_body(env, 1))
    barrier = Barrier(2)
    with TestClient(create_app(replace(env.settings, full_demo_enabled=True))) as client:
        def register(index, body):
            barrier.wait(timeout=5)
            return register_invoice(client, env, index, body, f"invoice-{index}")
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(register, index, body) for index, body in enumerate(bodies)]
            replies = [future.result(timeout=10) for future in futures]
        assert sorted(reply.status_code for reply in replies) == [202, 409]
        loser = next(reply for reply in replies if reply.status_code == 409)
        assert loser.json()["error"]["code"] == "duplicate_invoice"

        # The winning selection stays protected if a projection is rebuilt.
        winner = next(index for index, reply in enumerate(replies) if reply.status_code == 202)
        with env.session_factory() as session, session.begin():
            session.get(Procurement, env.procurements[winner].id).invoice_hash = None
        loser_index = 1 - winner
        blocked = register_invoice(client, env, loser_index, bodies[loser_index], "retry-loser")
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "duplicate_invoice"
        replay = register_invoice(client, env, winner, bodies[winner], f"invoice-{winner}")
        assert replay.status_code == 202
        assert replay.json()["operation"]["operationId"] == replies[winner].json()["operation"]["operationId"]


def register_invoice(client, env, index, body, key):
    return client.post(
        f"/v2/procurements/{env.procurements[index].id}/chain/invoice-and-goods", json=body,
        headers=auth(env.tokens["foundation"], key),
    )


def test_full_demo_guards_legacy_invoice_hash_but_accepts_distinct_bytes(route_env):
    env = route_env
    env.states(procurement="reserved", chain_enum=4)
    original = register_invoice(env.client, env, 0, invoice_body(env, 0), "legacy-invoice")
    assert original.status_code == 202

    with TestClient(create_app(replace(env.settings, full_demo_enabled=True))) as client:
        duplicate = register_invoice(client, env, 1, invoice_body(env, 1), "duplicate")
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "duplicate_invoice"
        distinct = register_invoice(client, env, 1, invoice_body(env, 1, "fe" * 32), "distinct")
        assert distinct.status_code == 202


def test_full_demo_blocks_drift_both_at_http_queue_and_worker(route_env):
    env = route_env
    env.states(procurement="reserve_approval_pending", chain_enum=3)
    path = f"/v2/procurements/{env.procurements[0].id}/chain/reserve"
    env.gate.projects[env.projects[0].business_id][5] = 1
    with TestClient(create_app(replace(env.settings, full_demo_enabled=True))) as client:
        env.gate.policy_epoch = 2
        blocked = client.post(path, json={"reserveAmountAtomic": "60000000"},
                              headers=auth(env.tokens["foundation"], "policy-already-changed"))
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "demo_policy_changed"
        env.gate.policy_epoch = 1
        queued = client.post(path, json={"reserveAmountAtomic": "60000000"},
                             headers=auth(env.tokens["foundation"], "policy-changes-after-queue"))
        assert queued.status_code == 202
        operation_id = UUID(queued.json()["operation"]["operationId"])
        env.gate.policy_epoch = 2
        worker = ChainWorker(env.settings.database_url, env.gate)
        try:
            assert worker.once()
        finally:
            worker.close()
        result = client.get(f"/v2/operations/{operation_id}", headers=auth(env.tokens["foundation"]))
        assert result.status_code == 200
        assert result.json()["status"] == "requires_attention"
        assert result.json()["errorCode"] == "demo_policy_changed"
        assert env.gate.broadcast_calls == 0

"""Drive normal V2 settlement refunds through the local HTTP/worker boundary."""

from test_full_simulation_http import full_env  # noqa: F401


def test_close_requires_independent_review_and_original_donors_claim(full_env):
    e = full_env
    registry = "PoGRegistryV2"
    escrow = "ProcurementEscrowV2"
    donor_amounts = {"donor": 60_000_000, "donor-fixture-b": 40_000_000}
    donor_wallets = {
        "donor": e.gate.roles["donorA"],
        "donor-fixture-b": e.gate.roles["donorB"],
    }

    project = e.post("/v2/projects", {
        "title": "Local refund lifecycle",
        "publicSummary": "Fictional donor refunds in MockHKD",
        "recipientUserId": e.ids["recipient"],
        "humanApproverUserId": e.ids["admin"],
    }, "foundation", "refund-project")["project"]
    project_url = "/v2/projects/" + project["id"]
    e.confirmed(project_url + "/chain/create", {}, "foundation", "refund-register")
    url = project_url + "/refund"
    expected = {"confirm": True}

    def assert_close_blocked(code):
        state = e.get(url, "foundation")
        assert not state["canRequest"] and state["requestBlockReason"] == code
        rejected = e.post(url + "/request", expected, "foundation", "closure-" + code, 409)
        assert rejected["error"]["code"] == code

    for donor, amount in donor_amounts.items():
        funding = e.post("/v2/mock-exchanges/funding", {
            "projectId": project["id"], "hkdCents": str(amount // 10_000), "confirm": True,
        }, donor, "refund-fund-" + donor)
        assert_close_blocked("refund_project_operations_pending")
        e.drain(funding["operation"]["operationId"])
        assert_close_blocked("refund_funding_unreconciled")
        e.confirmed(project_url + "/funded-donations", {
            "fundingOperationId": funding["exchange"]["operationId"],
            "amountAtomic": str(amount), "confirm": True,
        }, donor, "refund-donate-" + donor)

    e.post(url + "/request", expected, "admin", "human-request", 403)
    e.post(url + "/claim", expected, "donor", "early-claim", 409)
    close = e.post(url + "/request", expected, "foundation", "request")["operation"]
    pending = e.post("/v2/mock-exchanges/funding", {
        "projectId": project["id"], "hkdCents": "100", "confirm": True,
    }, "donor", "blocked-funding", 409)
    assert pending["error"]["code"] == "project_close_pending"
    e.drain(close["operationId"])
    assert e.get(url, "foundation")["state"] == "closing"
    e.post(url + "/execute", expected, "foundation", "early-execute", 409)
    state = e.get(url, "admin")
    assert state["canApprove"] and not state["refundSnapshotted"]
    terms = {"confirm": True, "expectedTermsHash": state["closeTermsHash"]}
    e.post(url + "/approve", terms, "foundation", "foundation-approve", 403)
    e.post(url + "/approve", {**terms, "expectedTermsHash": "0x" + "ff" * 32}, "admin", "wrong-terms", 409)
    approval = e.post(url + "/approve", terms, "admin", "human-approve")["operation"]
    replay = e.post(url + "/approve", terms, "admin", "human-approve")["operation"]
    assert replay["operationId"] == approval["operationId"] and replay["replayed"]
    pending = e.post(url + "/approve", terms, "admin", "pending-approval", 409)
    assert pending["error"]["code"] == "signing_nonce_in_use"
    e.drain(approval["operationId"])
    assert e.get(url, "foundation")["canExecute"]
    e.confirmed(url + "/execute", expected, "foundation", "execute")
    assert e.get(url, "donor")["refundPoolAtomic"] == "100000000"

    for donor, amount in donor_amounts.items():
        own = e.get(url, donor)
        assert own["refundSnapshotted"] and own["canClaim"] and own["donorRefundAtomic"] == str(amount)
        balance_before = e.gate.call("MockHKD", "balanceOf", donor_wallets[donor])
        e.confirmed(url + "/claim", expected, donor, "claim-" + donor)
        assert e.gate.call("MockHKD", "balanceOf", donor_wallets[donor]) - balance_before == amount
        assert e.get(url, donor)["donorClaimed"] is True
        e.post(url + "/claim", expected, donor, "second-claim-" + donor, 409)

    assert e.get(url, "foundation")["state"] == "closed"
    assert e.gate.call(registry, "getProject", project["businessId"])[7] == 3
    assert e.gate.call(escrow, "getLedger", project["businessId"])[5] == 100_000_000

    project = e.post("/v2/projects", {
        "title": "Unresolved procurement",
        "publicSummary": "Active purchase must be resolved before closure",
        "recipientUserId": e.ids["recipient"], "humanApproverUserId": e.ids["admin"],
    }, "foundation", "unresolved-project")["project"]
    project_url = "/v2/projects/" + project["id"]
    url = project_url + "/refund"
    e.confirmed(project_url + "/chain/create", {}, "foundation", "unresolved-register")
    procurement = e.post("/v2/procurements", {
        "projectId": project["id"], "title": "Unreserved order",
        "vendorWallet": e.gate.roles["vendor"], "budgetCapAtomic": "1000000",
    }, "foundation", "unresolved-procurement")["procurement"]
    e.confirmed("/v2/procurements/" + procurement["id"] + "/chain/create", {}, "foundation", "unresolved-create")
    assert_close_blocked("refund_procurements_open")
    assert e.get(url, "foundation")["state"] == "active"

# Proof of Giving (PoG)

**See what a donation funded, what evidence backs it, and who approved the release.**

PoG is a student-built donation transparency prototype from the **HacKU 2026 FinTech track**. It follows a project from restricted donations to procurement, delivery confirmation and settlement. AI-assisted document review is designed to surface discrepancies for an authorized reviewer. Smart contracts enforce the conditions for releasing project funds.

[View the no-login demo walkthrough](docs/DEMO_WALKTHROUGH.md) · [Run the demo locally](demos/streamlit/README.md#run-from-the-repository-root) · [Explore the technical overview](docs/PROJECT_OVERVIEW.md)

![PoG approval desk with a scripted finding that 8 of 10 items were reported received, while receipt confirmation and human release authorization are pending.](docs/images/approval-desk.png)

*Streamlit showcase using fictional evidence and a scripted review finding.*

## Why we built it

News reports questioning how charitable donations were used prompted us to ask what evidence a donor can see after giving. PoG links a project's funds to its purchase order, invoice, delivery record and approval trail so that a donor can understand why a payment moved forward or why funds remain locked.

## The demo in 60 seconds

A fictional project has **HK$5,000 equivalent in test units** and an invoice for **10 fans × HK$250 = HK$2,500**.

| Snapshot | What the donor or reviewer sees |
| --- | --- |
| **Review required** | The delivery record shows 8 of 10 fans. Receipt confirmation is missing, human approval is pending, and the release is HK$0. |
| **Ready for release** | The example now includes confirmation of all 10 items and separate human approval for HK$2,500. The funds are still locked at this step. |
| **Released to Foundation** | Only the HK$2,500 invoice amount is released. HK$2,500 stays locked in the active project. |
| **Supplier settlement recorded** | A separate simulated record shows the Foundation's payment to the supplier and a human settlement check. |

The showcase switches between fictional snapshots. It uses scripted findings and makes no model calls or transfers. It runs on its own, with no wallet, database or blockchain required. [Demo screenshots and walkthrough](docs/DEMO_WALKTHROUGH.md)

## How the proposed workflow works

1. **Fund a project.** The Foundation creates the project. Donors use MockHKD test tokens to fund its escrow. An authorized procurement approval can reserve a budget while the money remains locked.
2. **Check the evidence.** A document review can flag discrepancies in purchase orders, invoices or delivery records. A recipient independently confirms what arrived. Original files stay in controlled storage. Recorded hashes let reviewers check whether a file matches the version referenced in a decision.
3. **Authorize release.** An authorized human makes the funding decision. The V2 contracts check the evidence commitments, receipt and approvals before releasing the approved invoice amount to the Foundation.
4. **Record settlement.** The Foundation pays the supplier in a separate step. The proposed workflow records payment evidence and human reconciliation separately from the escrow release. All payment paths demonstrated here use test units or simulated records.

See [Foundation settlement flow](docs/FOUNDATION_SETTLEMENT_FLOW.md) and the [V2 contract interface](docs/M2_V2_INTERFACE_IMPLEMENTED.md).

## What is available in this repository

| Component | Technology | What you can inspect or run |
| --- | --- | --- |
| [Showcase](demos/streamlit/README.md) | Python, Streamlit | Donor and approval views with four fictional snapshots, evidence downloads and tests. |
| [Role-based portal](docs/PORTAL_README.md) | Next.js, React, TypeScript | Donor, Foundation, Recipient and Admin workspaces with local JSON persistence and fixed review examples. |
| [API and database](services/api/README.md) | Python, FastAPI, PostgreSQL | Evidence versions, a transaction worker and a ledger read model. The published API-to-Anvil flow reaches recipient receipt confirmation. |
| [Smart contracts](contracts/src/ProcurementEscrowV2.sol) | Solidity, Foundry, Anvil | MockHKD, project escrow, approval and receipt checks, invoice-limited release, mock settlement and refunds. Tested separately from the showcase. |
| [AI report interface](docs/ai/V2_A2_INTEGRATION_PROFILE_001.md) | JSON Schema, Python and TypeScript reference tools | Procurement and release report formats, [synthetic examples](docs/ai/examples/v2/README.md) and hash verification. The separate local Qwen diagnostic is outside the published stack. |

PoG is a prototype. The public showcase, portal and API have separate entry points. The team tested a limited Qwen purchase-order diagnostic separately. Live AI through final settlement, individual donor allocation proofs and real-money payments are outside the public prototype. [Status and verification boundaries](docs/STATUS.md)

## Run the published components

For the quickest demo, use Python 3.12+ and run these commands from the repository root on macOS or Linux. [Windows activation and demo checks](demos/streamlit/README.md#run-from-the-repository-root)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r demos/streamlit/requirements.txt
python -m streamlit run demos/streamlit/app.py
```

Open the local URL printed by Streamlit and choose **Approval desk**.

- **Portal** — Node.js 22+, pinned pnpm and a local demo environment. [Portal runbook](docs/PORTAL_README.md)
- **API and chain** — The API runtime lock targets macOS arm64. Use the A2 setup to run PostgreSQL, Anvil and the relevant worker processes. [API README](services/api/README.md) · [A2 runbook](docs/api/A2_RUNBOOK.md)
- **Contracts and local chain** — Use pinned Foundry and the documented loopback-only Anvil setup. [Local chain runbook](docs/M3_1_RUNBOOK.md)

## Verify the implementation

- [Showcase tests](demos/streamlit/test_app.py) cover the hold scenario, money conservation and the distinction between escrow release and supplier settlement.
- [Contract tests](contracts/test/ProcurementEscrowV2.t.sol) and the [verification script](scripts/check-blockchain.sh) exercise release rules and check the published ABI artifacts.
- [A2 live tests](services/api/live_tests) use PostgreSQL and an isolated Anvil instance. [GitHub Actions](https://github.com/Eason-NotFound/PoG/actions) shows checks for each commit.
- [Offline AI tools](docs/ai/tools/README.md) verify the published report format and hash vectors. The fixtures measure format compatibility. Model performance would require a separate evaluation.

## Next step

We want to test the review workflow with a charity finance team. A small pilot could measure which documents are routinely available, how long a review takes and what reviewers need from an AI finding before acting on it.

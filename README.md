# Proof of Giving (PoG)

**See what a donation funded, what evidence backs it, and who approved the release.**

PoG is a student-built donation transparency prototype from the **HacKU 2026 FinTech track**. It follows a project from restricted donations to procurement, delivery confirmation and settlement. AI-assisted document review is designed to surface discrepancies for an authorized reviewer. Smart contracts enforce the conditions for releasing project funds.

[Run the integrated local demo](docs/LOCAL_DEMO.md) · [View the no-login walkthrough](docs/DEMO_WALKTHROUGH.md) · [Explore the architecture](docs/PROJECT_OVERVIEW.md)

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

## How the integrated local demo works

1. **Fund a project.** The Foundation creates the project. Donors use MockHKD test tokens to fund its escrow. An authorized procurement approval can reserve a budget while the money remains locked.
2. **Check the evidence.** The Foundation registers the purchase order and invoice, the receiving role provides a signed confirmation, and an authorized reviewer assesses the materials. The offline AI fixtures demonstrate where PRE and FINAL review findings enter the process. Original files stay in controlled storage. Recorded hashes let reviewers check whether a file matches the referenced version.
3. **Authorize release.** An authorized human makes the funding decision. The V2 contracts check the evidence commitments, receipt and approvals before releasing the approved invoice amount to the Foundation.
4. **Record settlement.** The Foundation separately simulates redemption and supplier payment. Payment evidence and a separate human settlement approval are recorded after escrow release.

See [Foundation settlement flow](docs/FOUNDATION_SETTLEMENT_FLOW.md) and the [V2 contract interface](docs/M2_V2_INTERFACE_IMPLEMENTED.md).

## What is available in this repository

| Component | Technology | What you can inspect or run |
| --- | --- | --- |
| [Integrated demo](docs/LOCAL_DEMO.md) | Next.js, FastAPI, PostgreSQL, Foundry/Anvil | Project creation, MockHKD conversion and escrow, versioned evidence, role approvals, invoice-limited release, simulated supplier payment and settlement. Donors can check the project ledger by ID. |
| [Showcase](demos/streamlit/README.md) | Python, Streamlit | Read-only story with four fictional evidence and funding snapshots. |
| [Legacy portal mode](docs/PORTAL_README.md) | Next.js, local JSON | Standalone role and screen previews using their own demo ledger and fixed review examples. |
| [Smart contracts](contracts/src/ProcurementEscrowV2.sol) | Solidity, Foundry | MockHKD, project escrow, evidenced approvals, mock settlement and proportional donor refunds. |
| [AI report interface](docs/ai/V2_A2_INTEGRATION_PROFILE_001.md) | JSON Schema, Python and TypeScript reference tools | PRE/FINAL report formats, synthetic examples and hash verification. The optional Qwen integration produces an unsigned purchase-order diagnostic. |

The integrated demo uses explicitly labeled synthetic AI fixtures and separate test role accounts. MockHKD has no real value. The portal also supports normal project closure and proportional MockHKD refunds. Live final-invoice inference, bank transfers and per-donation allocation proofs remain future work. [Status and verification boundaries](docs/STATUS.md)

## Run the published components

- **Integrated local demo** — Follow the [startup and role walkthrough](docs/LOCAL_DEMO.md) on macOS arm64.
- **Streamlit showcase** — Follow the [standalone startup](demos/streamlit/README.md#run-from-the-repository-root), or use the [browser-only walkthrough](docs/DEMO_WALKTHROUGH.md).
- **Contracts and local chain** — Use pinned Foundry and the documented loopback-only Anvil setup. [Local chain runbook](docs/M3_1_RUNBOOK.md)

## Verify the implementation

- [Showcase tests](demos/streamlit/test_app.py) cover the hold scenario, money conservation and the distinction between escrow release and supplier settlement.
- [Contract tests](contracts/test/ProcurementEscrowV2.t.sol) and the [verification script](scripts/check-blockchain.sh) exercise release rules and check the published ABI artifacts.
- [Full simulation HTTP test](services/api/live_tests/test_full_simulation_http.py) uses PostgreSQL and isolated Anvil to check funding, approval, release and simulated settlement. [GitHub Actions](https://github.com/Eason-NotFound/PoG/actions) shows checks for each commit.
- [Offline AI tools](docs/ai/tools/README.md) verify the published report format and hash vectors. The fixtures measure format compatibility. Model performance would require a separate evaluation.

## Next step

We want to test the review workflow with a charity finance team. A small pilot could measure which documents are routinely available, how long a review takes and what reviewers need from an AI finding before acting on it.

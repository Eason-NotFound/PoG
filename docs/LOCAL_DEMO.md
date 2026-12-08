# Run PoG locally from donation to settlement

The integrated demo connects the original four-role Next.js portal to FastAPI, PostgreSQL and Anvil. It uses MockHKD test tokens, a simulated HKD ledger and explicitly labeled PRE and FINAL AI fixtures. The [no-login walkthrough](DEMO_WALKTHROUGH.md) is available for a quick overview.

## Start an isolated demo

Use a fresh checkout on **macOS arm64** with Conda, Python 3, Node.js 22+, pnpm 11.25.0 and Foundry 1.8.4. Run commands from the repository root. This setup keeps its state in ignored directories inside the checkout. Choose free ports if any of the example ports are already in use.

### 1. Install and start the local dependencies

```sh
conda create --prefix .local/runtime --file services/api/conda-osx-arm64.lock
.local/runtime/bin/python -m pip install --requirement services/api/requirements.lock
npx pnpm@11.25.0 install --frozen-lockfile

export POG_POSTGRES_PORT=55433
services/api/scripts/postgres-local.sh up
forge build
python3 scripts/local-chain.py up --port 18546 --state-dir "$PWD/contracts/deployments/local/full-demo"
python3 scripts/local-chain.py verify --port 18546 --state-dir "$PWD/contracts/deployments/local/full-demo"
```

### 2. Configure the API and test identities

Create `.local/full-demo-api.env` with the following settings and keep the file private. Create it from the repository root and source it from that same directory. Replace each empty password with a different test password of at least 12 characters. The four interactive accounts are `foundation`, `donor`, `recipient` and `admin`. The last two password variables provision an internal AI fixture and a second test donor.

```sh
. "$PWD/.local/postgres/connection.env"
export PYTHONPATH="$PWD/services/api/src"
export POG_STORAGE_ROOT="$PWD/.local/full-demo-evidence"
export POG_BIND_HOST=127.0.0.1
export POG_BIND_PORT=18081
export POG_A1_RUN_ID=pog-full-local
export POG_A1_INSTANCE_ID=pog-full-local-instance
export POG_A2_CHAIN_ENABLED=true
export POG_A2_CHAIN_MANIFEST="$PWD/contracts/deployments/local/full-demo/manifest.json"
export POG_A2_DEMO_SIGNING_ENABLED=true
export POG_FULL_DEMO_ENABLED=true
export POG_OFFLINE_DEMO_ENABLED=true
export POG_AI_DIAGNOSTIC_ENABLED=false
unset POG_OFFLINE_DEMO_REPORTS_FILE

export POG_SEED_FOUNDATION_PASSWORD=''
export POG_SEED_RECIPIENT_PASSWORD=''
export POG_SEED_DONOR_PASSWORD=''
export POG_SEED_ADMIN_PASSWORD=''
export POG_SEED_AI_FIXTURE_PASSWORD=''
export POG_SEED_DONOR_B_PASSWORD=''
```

Load that environment, apply the migrations, then provision only the owned local fixture accounts and simulated opening balance.

```sh
. .local/full-demo-api.env
(cd services/api && ../../.local/runtime/bin/alembic upgrade head)
.local/runtime/bin/python -m pog_api.cli seed-chain-demo --confirm-chain-demo-fixtures
.local/runtime/bin/python -m pog_api.cli provision-full-simulation \
  --confirm-simulation-fixtures --donor-opening-hkd-cents 100000
```

Start each command below in its own terminal, from the repository root after sourcing `.local/full-demo-api.env` in that terminal.

| Process | Command |
| --- | --- |
| API | `.local/runtime/bin/python -m pog_api` |
| Chain worker | `.local/runtime/bin/python -m pog_api.cli chain-worker` |
| Chain indexer | `.local/runtime/bin/python -m pog_api.cli chain-indexer` |
| Simulated payment worker | `.local/runtime/bin/python -m pog_api.cli payment-worker` |

Open [API readiness](http://127.0.0.1:18081/ready) and check that `ready` is `true`.

### 3. Open the original portal

From another terminal, run the portal with these explicit local settings.

```sh
POG_DEMO_MODE=false \
POG_A2_INTEGRATION=true \
POG_A2_API_URL=http://127.0.0.1:18081 \
POG_FULL_DEMO=true \
POG_OFFLINE_DEMO_ENABLED=true \
POG_AI_DIAGNOSTICS=false \
npx pnpm@11.25.0 exec next dev --hostname 127.0.0.1 --port 3102
```

Open [PoG login](http://127.0.0.1:3102/login). Use a separate browser profile for each role, or sign out before switching accounts. The local portal, API, database and chain all stay on this machine.

## Walk through the four roles

This example uses **HK$100.00 simulated funding**, an **80.00 MockHKD reservation** and a **72.00 MockHKD invoice**. The [repository's synthetic test PDFs](ai/examples/v2/README.md) work as upload fixtures. Their contents illustrate file binding. Set the example amounts in the portal forms.

| Step | Who and what to do | What to confirm |
| --- | --- | --- |
| 1. Create the project | **Foundation** creates a project draft and uses the project details to submit on-chain creation. | Wait for a confirmed Active project. Note its project UUID or on-chain ID. |
| 2. Fund the project | **Donor** selects that project, requests an HK$100.00 quote, confirms simulated conversion and donates from the reconciled credit. | Conversion and donation have separate statuses. The deposit raises the project's locked balance by 100.00 MockHKD. |
| 3. Register a purchase | **Foundation** creates a procurement draft with a budget cap of at least 80.00 against the active project, submits its on-chain creation, then uploads and registers the purchase order, request and goods request. Use `po-001.pdf`, `request-001.pdf` and `goods-request-001.pdf`. | Wait for the purchase order to be recorded and select the **PRE** offline AI fixture. The sample text is fictional and the signed fixture is separately labeled. |
| 4. Authorize and reserve | **Admin** prepares the 80.00 MockHKD reserve authorization, reviews it, explicitly signs it and submits it. **Foundation** executes the approved reservation. | A prepared, signed or queued action is still pending. A confirmed reservation locks the amount for this procurement without sending it to the Foundation. |
| 5. Submit invoice and receipt | **Foundation** uploads `invoice-001.pdf` and `grn-001.pdf` as invoice and goods evidence, then enters 72.00 as the invoice amount. **Recipient** uploads `receipt-001.pdf` and prepares, signs and submits the receipt for the selected procurement. | Wait for confirmed receipt. Foundation then requests the **FINAL** offline AI fixture. Admin can inspect the evidence and labeled review material. |
| 6. Approve and release | **Admin** prepares, signs and submits the release authorization. **Foundation** executes the approved release in the funds view. | The invoice amount of 72.00 moves to the Foundation. The active project keeps 28.00 locked. Supplier payment is still outstanding. |
| 7. Record simulated settlement | **Foundation** performs mock redemption, records simulated supplier payment and submits the settlement evidence. **Admin** approves settlement with a separate authorization. **Foundation** executes settlement confirmation. | One 72.00 escrow release and one separate simulated supplier payment are visible. The project still has 28.00 locked. |
| 8. Inspect the result | **Donor** opens project lookup and searches by the complete project UUID or the `0x`-prefixed on-chain project ID. | The lookup shows the selected project's verified ledger and project totals. Individual donation-to-item allocation proofs are outside this walkthrough. |

If an operation is queued, wait for the worker and indexer to finish. If it shows `requires_attention`, use the operation details and the [API runbook](api/A2_RUNBOOK.md) before retrying. Keep the database, chain and evidence together for any run you want to inspect later.

## Close the project and refund the unused balance

Complete all procurements and resolve any pending funding first.

1. In **Foundation → Projects and budgets**, open **Project closing and refunds**, select the project and request closing.
2. In **Admin → Audit records**, select the project in the same section. Review the displayed balance and approve the exact close terms.
3. The **Foundation** refreshes the section and finalizes the project. The approved refund pool becomes claimable.
4. In **Donor → Explore projects**, select the project and claim the displayed MockHKD refund. Each donor claims only to their own original wallet.

The example leaves 28 MockHKD after paying the 72 MockHKD invoice out of 100. If two donors deposited 60 and 40, the refund amounts are 16.8 and 11.2. Resolve outstanding procurements and funding credits before closing.

## Verify and stop

- Frontend unit tests, typecheck and build use `npx pnpm@11.25.0 test`, `npx pnpm@11.25.0 typecheck` and `npx pnpm@11.25.0 build`.
- The [full simulation HTTP test](../services/api/live_tests/test_full_simulation_http.py) checks the API, PostgreSQL and isolated Anvil from funding through settlement and proportional refunds using synthetic reports. The [API verification workflow](../.github/workflows/api.yml) defines its managed test database and Anvil process. Use separate test state for that suite.
- Stop the Next.js, API and worker terminals with Ctrl+C. To stop the dependencies for this checkout, use `python3 scripts/local-chain.py stop --port 18546 --state-dir "$PWD/contracts/deployments/local/full-demo"` and `POG_POSTGRES_PORT=55433 services/api/scripts/postgres-local.sh stop`.

The workflow uses simulated HKD and test tokens throughout. The optional [Qwen diagnostic](api/AI_DIAGNOSTIC_INTERFACE.md) is limited to a purchase-order review report and has its own service setup. The integrated portal supports normal MockHKD closure and claims. The accepted V2 does not resolve disputes after a Foundation return has blocked a full supplier settlement.

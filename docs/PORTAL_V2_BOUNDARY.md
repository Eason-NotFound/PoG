# Portal modes and V2 integration boundary

The [integrated portal](LOCAL_DEMO.md) uses a same-origin server-side adapter
for the separate FastAPI service. FastAPI checks project and action permissions,
stores original evidence and queues the permitted operations. Workers and the
indexer use one verified local Anvil deployment. The standalone legacy JSON
mode and the Streamlit showcase have their own simulated state.

| Boundary | Integrated portal |
| --- | --- |
| Identifiers | It displays API UUIDs and chain business IDs separately. Project lookup accepts either and verifies that the current ledger response matches the selected project. |
| Amounts | V2 token amounts are six-decimal atomic integers. The mock HKD ledger uses cents. Conversions use explicit rates and integer arithmetic. |
| Evidence | A submitted object references immutable file versions. File fingerprints and ABI-encoded contract commitments have distinct algorithms and purposes. |
| AI | An explicit demo fixture signs synthetic risk evidence under the test AI identity. An optional live Qwen PRE report is unsigned. |
| Authorization | Recipient receipt and human reserve, release and settlement approvals are separate actions. |
| Confirmation | An accepted HTTP request, a submitted transaction and a confirmed chain event are distinct states. The UI waits for confirmed facts to unlock subsequent actions. |
| Donor visibility | The donor sees a verified project ledger and the activity permitted for their account. Individual-donation allocation and private attachment verification are outside that lookup. |

The V2 contract source, generated ABI and [implemented interface](M2_V2_INTERFACE_IMPLEMENTED.md)
define the contract behavior. `BudgetReserved` confirms reservation.
`FundsReleasedToFoundation` confirms transfer of the approved invoice amount to
the Foundation. Mock redemption, supplier payment evidence and human settlement
approval are separate actions before `MockPaymentConfirmed`.

The Registry checks current evidence and the allowed AI signer. It does not
automatically veto a reserve or release based on an AI outcome or risk score.
An authorized human vote remains required. The local manifest separates the
test role wallets. Production independence requires separate governance of the
configured approval policy.

Legacy JSON mode checks tagged attachments and writes demo payments at the
original procurement amount. Its fixed risk scores, lookup by SHA-256 and
standalone donor records are specific to that demonstration. The older
`executePayment` / `PaymentExecuted` UI proposal predates the current V2
release-to-Foundation model.

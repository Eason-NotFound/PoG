# PoG demo walkthrough

This walkthrough opens directly on GitHub. For an interactive version of these fictional snapshots, [run the Streamlit showcase](../demos/streamlit/README.md#run-from-the-repository-root). To operate the four roles against a local API and Anvil, [run the integrated prototype](LOCAL_DEMO.md).

## 1. A delivery record reports 8 of 10 items

In this fictional example, a Foundation has HK$5,000 equivalent in project funds. It orders 10 fans at HK$250 each, for a total invoice of HK$2,500. The delivery record reports eight. In **Approval desk**, the example AI finding points to the discrepancy and the release stays blocked. A reviewer needs independent receipt confirmation and a separate human release authorization.

![Approval desk showing the two missing items, a missing receipt confirmation and a pending release authorization.](images/approval-desk.png)

## 2. Receipt and approval are recorded

In **Ready for release**, the recipient has confirmed all 10 fans and a human has authorized the HK$2,500 invoice amount. The ready snapshot still shows HK$0 released. Select **Released to Foundation** to see the separate release record. The approved HK$2,500 moves to the Foundation in the example and the other HK$2,500 stays locked to the active project.

## 3. The supplier payment has its own evidence

Select **Supplier settlement recorded**, then open the payment and settlement entry under the fictional evidence pack. The record links the supplier payment to the invoice, prior Foundation release and human settlement check. The same HK$2,500 is used for the supplier payment, so the project records only one outflow from escrow.

![Fictional settlement record showing an invoice, the HK$2,500 equivalent demo supplier payment and a separate human settlement confirmation.](images/supplier-settlement.png)

## What this demo demonstrates

The snapshots show which questions each role can answer. A donor can see what the project ordered and how much is still locked. A reviewer can see why the release is blocked and which evidence is missing. A Foundation can distinguish funds received from a settled supplier payment.

The showcase uses fictional data, scripted review text and example fingerprints. Switching snapshots makes no AI calls, signatures or transfers. The Solidity rules, API integration and AI report format can be reviewed separately. [Published component status](STATUS.md) · [Technical overview](PROJECT_OVERVIEW.md)

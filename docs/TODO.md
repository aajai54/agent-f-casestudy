# TODO

## Review payments

- [ ] Finance reviews the 120 payments that settle no invoice.
- [ ] Finance reviews the 69 payments whose invoice has another amount.
- [ ] Decide how an accepted difference (cash discount, bank fees) is recorded. Until
      then, these payments stay on the list even if the match is confirmed.

The list is the view `vw_unmatched_payments`. It is not copied here because it contains
customer data. It has exactly the payments that the bank reconciliation chart does not
show as `matched`. `invoice_numbers` names the invoices of `amount_differs`.

| `review_reason` | Payments | What to decide |
| --- | --- | --- |
| `amount_differs` | 69 | Invoice found, but its payments are lower or higher than its amount |
| `similar_reference` | 57 | Text resembles an invoice number; find the right invoice |
| `no_reference` | 63 | No invoice number; identify the payment or leave it unmatched |
| `reference_not_usable` | 0 | Number is exact, but unknown, in the wrong direction or not adding up |
| `awaiting_decision` | 0 | Marked `suggested` or `manual_review` |
| `matched_without_invoice` | 0 | Marked `matched`, but no invoice is set |

Counts are from the exports imported on 30 November 2026.

To assign a payment to an invoice, set `matched_invoice_no` and `reconciliation_status =
'matched'` on the bank transaction. Importing the file again does not overwrite them. The
payment leaves the list if all payments of the invoice then equal its amount.

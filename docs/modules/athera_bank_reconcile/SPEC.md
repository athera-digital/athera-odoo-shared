# athera_bank_reconcile — SPEC

Phase 1 step 3b (`docs/PHASE1.md`). In Odoo 20 CE every bank statement line is a journal entry: bank account ↔ the journal's suspense account. Clearing the suspense line (matching it to an invoice, bill or payment, or booking it to an expense account) is done by the Enterprise matching screen (`account_accountant`); CE only has `account.move.line.reconcile()` and `action_undo_reconciliation()`. This module adds the matching for CE.

## Users and access
- Menu *Accounting → Accounting → Transactions → Rekonsiliasi Bank*: statement lines not yet reconciled (`is_reconciled = False`) of bank/cash journals, groups `account.group_account_user` and `account.group_account_manager` (the CE groups that may edit entries).
- Each line opens the wizard *Cocokkan Mutasi*; the list also has the action *Cocokkan otomatis* for the selected lines.
- Undo = CE's `action_undo_reconciliation` (button *Batalkan rekonsiliasi* on the line), which puts the suspense line back.

## Candidates
For one statement line, the candidates are CE's own `_get_default_amls_matching_domain()` (posted, not reconciled, reconcilable account, same or child company, payments only via their outstanding account), limited to:
- the opposite direction: money in (amount > 0) matches debit residuals (customer invoices, outstanding receipts); money out matches credit residuals (vendor bills, outstanding payments);
- the line's partner when the line has one.

Each candidate gets a score; the wizard lists them best first (max 50):
| Rule | Score |
|---|---|
| The move name (e.g. `INV/2026/00012`), its `ref` or `payment_reference` appears in the line label or reference (case- and space-insensitive, at least 4 characters) | 100 |
| Residual = remaining amount of the line | 50 |
| Same partner as the line | 20 |

## Matching (wizard *Cocokkan Mutasi*)
1. The user ticks one or more candidates and/or adds write-off lines (account, label, amount — e.g. *Biaya administrasi bank*). The wizard shows the remaining amount (line amount − selected residuals − write-offs).
2. *Cocokkan* replaces the suspense line of the statement line's entry with:
   - per candidate: a line on the candidate's account and partner for `min(candidate residual, what is left)`, then `reconcile()` with the candidate (a partly paid invoice stays open for the rest);
   - per write-off: a line on its account;
   - if anything is left: a suspense line for the rest (the statement line stays *not reconciled*, so it can be matched again later).
3. If the statement line has no partner and all candidates share one partner, that partner is set on the line.

Same currency only: lines and candidates in a currency other than the journal's are not offered (release 1 = IDR); multi-currency is out of scope.

## Auto-match (*Cocokkan otomatis*)
For each selected line, match automatically only when exactly one candidate has score ≥ 150 (reference + amount) or, without a reference hit, exactly one candidate has the same partner and the exact amount (score 70) and the line has that partner. Everything else is left for the wizard. The result message says how many lines were matched and how many left.

## Out of scope (release 1)
Reconciliation models / rules, multi-currency, matching one invoice across several statement lines in one step (works as several partial matches), cash-basis taxes beyond what CE's `reconcile()` already does.

## Checks (`make test`)
- Customer invoice 1,110,000 posted + statement line +1,110,000 with the invoice number in the label → candidate score 170 first; *Cocokkan* → line reconciled, no suspense line left, invoice `payment_state` paid.
- Vendor bill + money-out line with partner, no reference → auto-match matches it; two equal bills → auto-match leaves it.
- Partial: line 600,000 for an invoice of 1,000,000 → invoice partial, residual 400,000, line reconciled.
- Write-off: line −6,500 to *biaya bank* account → reconciled, expense line 6,500.
- Under-match: candidate smaller than the line → suspense keeps the rest, line not reconciled; second match later reconciles it.
- Undo → suspense line back, invoice not paid again.
- User without accounting rights → access refused.

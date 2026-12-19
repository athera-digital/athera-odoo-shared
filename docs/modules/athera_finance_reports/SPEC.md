# athera_finance_reports — SPEC

Phase 5 step A3 (finance half; `docs/PHASE5.md`). Reports for the Finance app (`athera_finance`). Split from the
accounting reports so each app keeps its own modules (owner 2026-12-19: finance and accounting in different modules).

## 1. Existing Odoo first
| CE has | Used as |
|---|---|
| `account.move.line` stored `amount_residual`, `reconciled`, `date_maturity`, `account_type` | Source of the aged view |
| Action *Partner Ledger* `account.action_account_moves_ledger_partner` (journal items grouped by partner, no opening balance, no menu) | Kept; our ledger adds opening / closing per partner for a period |
| Pivot, graph, list export (XLSX) in the web client | Used instead of custom XLSX code |

## 2. Access
Finance App User: read aged view, run the partner ledger. Multi-company rule on the aged view.

## 3. Features
- **Aged Receivable / Aged Payable** (`athera.finance.aged`, SQL view, as of today): one row per open posted receivable/payable item;
  open amount positive for both kinds; buckets Not Due, 1-30, 31-60, 61-90, 91-120, > 120 days after the due date (no due date → document date);
  one amount column per bucket. List (bucket columns + totals), pivot partner × bucket, bar graph per bucket; filters Overdue, > 90 days, due date;
  group by partner, age, account, company. Row button opens the document.
- **Partner Ledger** (wizard + transient lines): period, receivable / payable / both, optional partners → per partner opening, debit, credit,
  closing; list with totals, pivot, graph; row button opens the period's journal items of that partner.
- Finance overview: *Open Receivable* / *Open Payable* now open the aged reports.

## 4. Out of scope
Aged balance as of a past date, multi-currency columns, follow-up levels (A4).

## Checks (`make test`)
Buckets per invoice due −5/10/45/75/100/200 days; bucket columns sum to the open amount; payable positive; partial payment → residual;
ledger opening + debit − credit = closing and = journal items; views load; menus visible to Finance User; overview link total = receivable figure.
Uninstall: module uninstalled, 0 xmlids, SQL view dropped.

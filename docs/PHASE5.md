# Phase 5 — Enterprise-parity modules for Community (plan)

Owner 2026-12-19: Phase 5 focuses on modules that fill Odoo Enterprise features missing in Community 20.
The brief's original Phase 5 (hospitality, rental, plantation verticals + corporate environment, DECISIONS F)
moves to Phase 6 *(default)*. Choices marked *(default)* wait for the owner's "ok default" or a change.

## Rules for this phase
- T4 applies to Enterprise as well: Enterprise code is under the Odoo Enterprise licence, so it is **never read, copied
  or used as a structure**. Only public feature descriptions (odoo.com docs, product pages) are references, listed in
  `docs/modules/<module>/REFERENCES.md` with the date checked. Module, model, field and method names are our own.
- `depends` = Odoo CE core + Athera modules only (T4); T10 per module (SPEC first, tests, `ir.access`, `id_ID`, migrations).
- Indonesian rules (tax, depreciation groups, PPh 21, BPJS) are checked against the regulation in force **when the module is built**.

## Audit — image `athera-odoo:20.0-0.13.0` (checked 2026-12-19)

Already filled by Athera modules: P&L + balance sheet (`athera_l10n_id_reports`), GL/TB (`athera_gl_tb`),
bank statement import (`athera_bank_statement_import`), bank reconciliation (`athera_bank_reconcile`).

Present in CE (no work): `account_check_printing`, `account_debit_note`, `spreadsheet_dashboard(_account)`, `hr_expense`,
`hr_holidays`, `hr_recruitment`, `hr_skills`, `hr_attendance`, `hr_timesheet`, `stock_landed_costs`, `purchase_requisition`,
`sale_loyalty`, `mrp_account`, `stock_dropshipping`, `barcodes` (scanner plumbing only).

Missing (Enterprise only), ranked for UMKM/mid clients and Athera's own needs:

| Rank | Enterprise feature | Proposed Athera module | Size | Why |
|---|---|---|---|---|
| 1 | Accounting reports beyond P&L/BS (`account_reports`): aged receivable/payable, partner ledger, cash-flow statement, PPN summary | `athera_account_reports_extra` | M | Every client asks for umur piutang/hutang and arus kas |
| 2 | Payment follow-up (`account_followup`) | `athera_account_followup` | S | Overdue levels, reminder mail + wa.me link, follow-up report |
| 3 | Fixed assets + deferred revenue/expense (`account_asset`) | `athera_account_asset` | M–L | Depreciation per Indonesian fiscal group (straight-line / declining), disposal, deferred entries |
| 4 | Budget (`account_budget`) | `athera_account_budget` | S–M | Budget vs actual per account / analytic, monthly |
| 5 | Approvals (`approvals`) | `athera_approvals` | M | Multi-level approval for PO, payments, generic requests (onboarding already asks for PO approval levels) |
| 6 | Helpdesk (`helpdesk`) | `athera_helpdesk` | M | Tickets with SLA per segment; Athera ERP itself needs it (DECISIONS F SLA) |
| 7 | Barcode app (`stock_barcode`) | `athera_stock_barcode` | M | Scan-driven receipts, pickings, stock count on a phone/scanner |
| 8 | Subscriptions (`sale_subscription`) | `athera_sale_recurring` | M | Recurring invoices for clients' own customers (memberships, contracts) |
| 9 | Rental (`sale_renting`) | `athera_rental` | M | Rental periods, availability per serial, pick-up/return, deposit, late fee |
| 10 | Payroll (`hr_payroll`) | `athera_l10n_id_payroll` | L | PPh 21 TER, BPJS, THR = Release 2 (DECISIONS F); own track after ranks 1–9 |

Not in Phase 5 *(default)*: Sign, Documents, Knowledge, Studio, Gantt/Planning, Field Service, Quality, PLM, MRP work-order
tablet, WhatsApp API (needs a Meta BSP), VoIP, Marketing Automation, Social, Consolidation, spreadsheet editing, appraisal.

## Plan (one check per step)

Each module repeats the Phase 1 rhythm. Step `N.x` for rank N:

| Step | Work | Check |
|---|---|---|
| N.1 | SPEC + REFERENCES (public docs only) + CE tests of the modules it extends | CE tests 0 failed on our image |
| N.2 | Module | `make test` 0 failed (new tests named in the SPEC, e.g. aged buckets sum = open AR; depreciation schedule sum = cost − salvage) |
| N.3 | Demo script `scripts/demo/<module>.py` on a demo company | all `CHECK ok` locally |
| N.4 | Release + install on `demo_prod` | demo script `CHECK ok` on `demo_prod`; earlier demo scripts still ok |
| N.5 | Onboarding engine rule (answer → module) + expected case | athera-onboarding `make test` 0 fail |

Releases bundle 2–3 modules (e.g. ranks 1–2, 3–4, 5–6, 7–9) to keep deploys few.

## Exit criterion *(default)*
Ranks 1–9 installed on `demo_prod`, each demo script `CHECK ok`, each mapped in the onboarding engine.
Payroll (rank 10) continues as Release 2.

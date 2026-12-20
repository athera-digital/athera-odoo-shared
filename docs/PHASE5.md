# Phase 5 — Enterprise-parity modules for Community (plan)

Owner 2026-12-19: Phase 5 focuses on modules that fill Odoo Enterprise features missing in Community 20.
The brief's original Phase 5 (hospitality, rental, plantation verticals + corporate environment, DECISIONS F)
moves to Phase 6 *(default)* — plan in `docs/PHASE6.md` (2026-12-20). Choices marked *(default)* wait for the owner's "ok default" or a change.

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

Missing (Enterprise only). CE puts everything under one **Invoicing** app (`account.menu_finance`: Customers,
Vendors, Accounting, Reporting, Configuration); Enterprise `account_accountant` turns it into a full Accounting app.

### Track A — full accounting, split into Finance and Accounting (owner 2026-12-19: first, separate modules, not all in Invoicing)

Five apps, each with its own menu root and access groups:

| App (menu) | Module | Holds | Stays out |
|---|---|---|---|
| **Invoicing** (CE, unchanged) | `account` | Customer invoices, vendor bills, credit notes, customers/vendors, products | Journal entries, bank, reports |
| **Keuangan** (Finance) | `athera_finance` | Bank & cash accounts, incoming/outgoing payments, internal transfers, bank statement import + reconciliation (menus of `athera_bank_statement_import`, `athera_bank_reconcile` move here), cash position per account, aged receivable/payable, payment follow-up (A4) | Journal entries, COA, closing |
| **Akuntansi** (Accounting) | `athera_accounting` | Journal entries + items, manual journals, chart of accounts, journals, taxes, analytic, lock dates (period close), year-end closing entry, financial statements (P&L, balance sheet, GL/TB, cash-flow statement), tax (PPN summary, e-Faktur, PPh Final), deferred revenue/expense (A5) | Payments, bank, assets |
| **Aset** (Assets) | `athera_asset` | Fixed-asset register, categories per Indonesian fiscal group, depreciation boards, disposal/sale, revaluation; asset created from a vendor-bill line; depreciation posts to journals the Accounting app owns | Bank, payments |
| **Anggaran** (Budget) | `athera_budget` | Budgets per period with lines per account and/or analytic account, monthly split, budget vs actual (posted entries / analytic lines), theoretical amount, revisions, overspend view; own app (owner 2026-12-19) | Entries, payments |

Access *(default)*: each app has groups *User* and *Manager* that imply the CE `account` groups they need; Finance users
do not see journal entries or the COA, Accounting users see payments/bank read-only; a *CFO / Chief Accountant* user
gets both managers. The existing Athera modules keep working; only their menus move.

| Step | Module | Size |
|---|---|---|
| A1 ✅ 2026-12-19 (A1.1 + A1.2) | `athera_accounting`: app shell, groups, menu moves, lock dates + year-end closing | M |
| A2 ✅ 2026-12-19 | `athera_finance`: app shell, groups, menu moves, payments/transfers, cash position (+ glue `athera_finance_accounting`: CFO group) | M |
| A3 ✅ 2026-12-19 | Split in two modules (one per app): `athera_finance_reports` (aged AR/AP, partner ledger) and `athera_accounting_reports` (cash-flow statement, tax/PPN summary) | M |
| A4 ✅ 2026-12-19 | `athera_account_followup` (Finance): overdue levels, reminder mail + wa.me link | S |
| A5 ✅ 2026-12-19 (A5.1 + A5.2 + A5.3 demo `asset.py` + `v0.14.0` on `demo_prod` + N.5 onboarding PR #51) | `athera_asset` (own app **Aset**, owner 2026-12-19): fixed assets, depreciation per Indonesian fiscal group, disposal, revaluation, from vendor-bill line | M |
| A5b ✅ 2026-12-19 (A5b.1 + A5b.2 + A5b.3 demo `deferred.py` + `v0.14.0` on `demo_prod` + N.5 onboarding PR #51) | `athera_account_deferred` (Accounting): deferred revenue/expense from invoice/bill lines | S |
| A6 ✅ 2026-12-19 (A6.1 + A6.2 + A6.3 demo `budget.py` + `v0.14.0` on `demo_prod` + N.5 onboarding PR #51) | `athera_budget` (own app **Anggaran**, owner 2026-12-19): budget vs actual per account / analytic, monthly, revisions | S–M |

### Track B — other Enterprise features, after Track A

| Rank | Enterprise feature | Proposed Athera module | Size | Why |
|---|---|---|---|---|
| B1 ✅ 2026-12-20 (B1.1 SPEC + CE purchase tests 0 failed of 370; B1.2 module + glues; B1.3 demo `approvals.py`; B1.4 `v0.15.0` on `demo_prod`; B1.5 onboarding PR #53) | Approvals (`approvals`) | `athera_approvals` (own app **Persetujuan**) + glues `athera_approvals_purchase`, `athera_approvals_account`, `athera_approvals_hr` | M | Multi-level approval for PO, payments, generic requests (onboarding already asks for PO approval levels) |
| B2 ✅ 2026-12-20 (B2.1 SPEC, owner "ok default"; CE mail/portal/resource tests 0 failed of 598; B2.2 module; B2.3 demo `helpdesk.py`; B2.4 `v0.15.0` on `demo_prod`; B2.5 onboarding PR #53) | Helpdesk (`helpdesk`) | `athera_helpdesk` | M | Tickets with SLA per segment; Athera ERP itself needs it (DECISIONS F SLA) |
| B3 ✅ 2026-12-20 (B3.1 SPEC, CE stock/barcodes tests 0 failed of 730; owner "ok default"; B3.2 module PR #67; B3.3 demo `barcode.py` 41 `CHECK ok`; B3.4 `v0.16.0` on `demo_prod`; B3.5 onboarding PR #54) | Barcode app (`stock_barcode`) | `athera_stock_barcode` | M | Scan-driven receipts, pickings, stock count on a phone/scanner |
| B4 ✅ 2026-12-20 (B4.1 SPEC, owner "ok default", CE sale tests 0 failed of 341; B4.2 module; B4.3 demo `recurring.py` 29 `CHECK ok`; B4.4 `v0.16.0` on `demo_prod`; B4.5 onboarding PR #54) | Subscriptions (`sale_subscription`) | `athera_sale_recurring` (own app **Langganan**) | M | Recurring invoices for clients' own customers |
| B5 ✅ 2026-12-20 (B5.1 SPEC, owner "ok default", CE sale_stock/stock_account tests 0 failed of 442; B5.2 module, 0 failed of 14, `make test` 0/22 + 0/282; B5.3 demo `rental.py` 34 `CHECK ok`; B5.4 `v0.16.0` on `demo_prod`; B5.5 onboarding PR #54) | Rental (`sale_renting`) | `athera_rental` (own app **Sewa**) | M | Rental periods, availability per serial, pick-up/return, deposit, late fee |
| B6 ✅ 2026-12-20 (B6.1 SPEC, owner "ok default": two modules; CE hr tests 0 failed of 786; B6.2 modules + glues, `make test` 0 failed of 304; B6.3 demo `payroll.py` (Konveksi Demo Athera) 35 `CHECK ok`; B6.4 `v0.17.0` on `demo_prod`; B6.5 onboarding rule `hr.payroll`, onboarding `v0.10.0`) | Payroll (`hr_payroll`) | `athera_payroll` (own app **Penggajian**) + `athera_l10n_id_payroll` (+ glues `_holidays`, `_attendance`) | L | PPh 21 TER, BPJS, THR = Release 2 (DECISIONS F); own track after B1–B5 |

Not in Phase 5 *(default)*: Sign, Documents, Knowledge, Studio, Gantt/Planning, Field Service, Quality, PLM, MRP work-order
tablet, WhatsApp API (needs a Meta BSP), VoIP, Marketing Automation, Social, Consolidation, spreadsheet editing, appraisal.

## Development standard for every Phase 5 module (owner 2026-12-19)

Each SPEC has a section for each point below, and each module's tests check them.

1. **Existing Odoo first**: list the CE models, fields, actions and settings that already cover part of the feature;
   extend them (inherit) instead of creating parallel models. A new model needs a reason in the SPEC.
2. **Relations between modules**: name every link (e.g. bill line → asset, asset → journal entry, payment → statement line,
   PO → approval) with smart buttons both ways and record counts; `depends` kept minimal; optional bridges as small glue
   modules (`auto_install`) instead of hard dependencies.
3. **Buttons**: workflow buttons in the form header with a `statusbar`, visibility by state and group, confirmation on
   irreversible actions; smart buttons for linked records; no button that duplicates a CE one.
4. **Views per model**: list (with totals on amounts, optional columns), form (chatter where documents change state),
   kanban where cards help, **pivot** and **graph** (bar/line/pie) for every model with amounts or quantities, calendar
   where there are dates to plan.
5. **Search and filter**: search view with the fields people type, filters (state, period with date filters, "mine",
   overdue), group-by (partner, account, period, state), favourite-ready defaults on menu actions.
6. **Dashboard**: each app opens on an overview (kanban cards / graph+pivot actions, or a CE `spreadsheet_dashboard` where it fits),
   and its key figures are mapped for the Insight pages.
7. **Indonesian UI**: labels, menus, help texts and reports in Indonesian (`id_ID`), amounts in IDR format.
8. **Market-ready** (owner 2026-12-19: every module may be sold on a market): installs and uninstalls cleanly on a fresh
   CE DB, no Athera/client values hard-coded (URLs, keys, company names → settings), complete manifest (summary,
   description, category, author, website, licence, `20.0.x.y.z`, images), `static/description/` (icon, `index.html`,
   screenshots), user guide in `docs/modules/<module>/`, English source strings + `id_ID` translation.

Checks: a shared test helper asserts for each new model with amounts/quantities that list, form, search, pivot and graph
views exist and load (`get_views`), that each menu action opens without error for the User group, and that smart-button counts match
the linked records. The demo script exercises each workflow button once.

## Plan (one check per step)

Each module repeats the Phase 1 rhythm. Step `N.x` for module N (A1…B5):

| Step | Work | Check |
|---|---|---|
| N.1 | SPEC + REFERENCES (public docs only) + CE tests of the modules it extends | CE tests 0 failed on our image |
| N.2 | Module | `make test` 0 failed (new tests named in the SPEC, e.g. aged buckets sum = open AR; depreciation schedule sum = cost − salvage) |
| N.3 | Demo script `scripts/demo/<module>.py` on a demo company | all `CHECK ok` locally |
| N.4 | Release + install on `demo_prod` | demo script `CHECK ok` on `demo_prod`; earlier demo scripts still ok |
| N.5 | Onboarding engine rule (answer → module) + expected case | athera-onboarding `make test` 0 fail |

Releases bundle 2–3 modules (A1–A2, A3–A4, A5–A6 incl. A5b, B1–B2, B3–B5) to keep deploys few.

## Exit criterion *(default)*
Track A and B1–B5 installed on `demo_prod`, each demo script `CHECK ok`, each mapped in the onboarding engine.
Payroll (B6) continues as Release 2.

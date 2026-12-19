# athera_accounting — SPEC

Phase 5 step A1 (`docs/PHASE5.md`, track A). App **Akuntansi**: everything an accountant does with journal entries,
taken out of the CE *Invoicing* app. Finance functions (bank, payments) come in A2 (`athera_finance`); assets in A5 (`athera_asset`).

## 1. Existing Odoo first (CE `account` 20, image `20.0-0.13.0`)
| CE already has | Used as |
|---|---|
| Menus `account.menu_finance_entries` (Transactions: Journal Items, Analytic Items; Closing), `account.account_audit_menu` (Review → Journal Entries), `account.account_reports_legal_statements_menu`, `account.account_reports_taxes_and_fiscal_menu`, `account.account_account_menu` (COA, taxes, journals, currencies, fiscal positions, multi-ledger), `account.menu_analytic_accounting` | **Re-parented** under the new root, not copied |
| Views for `account.move` / `account.move.line`: list, form, kanban, pivot, graph, search | Reused; this module adds only missing filters/group-bys (section 5) |
| `res.company` lock dates: `fiscalyear_lock_date`, `tax_lock_date`, `sale_lock_date`, `purchase_lock_date`, `hard_lock_date` (+ `user_*` computes) and `account.lock_exception` | Enforcement stays CE; CE has **no screen** to set them → wizard (section 3a) |
| `account.secure.entries.wizard` (hash/inalterability) | Linked from the Closing menu, not changed |
| Equity account of type `equity_unaffected` (current-year earnings); prior years shown as "result brought forward" | Year-end allocation entry (section 3b) |
| Groups `account.group_account_readonly`, `group_account_basic`, `group_account_user`, `group_account_manager` | Implied by the new groups (section 2) |

New models: only the two wizards (3a, 3b) and the overview (6). Reason: CE has no model for these screens. One new field on `account.move` (`athera_allocation_date_to`) and one on `res.company` (`athera_retained_earnings_account_id`, in Settings → Fiscal Periods).

## 2. Users and access
| Group | Implies | Sees |
|---|---|---|
| *Akuntansi / Pengguna* `athera_accounting.group_user` | `account.group_account_user` | App Akuntansi: entries, journal items, statements, tax reports, COA read-only |
| *Akuntansi / Manajer* `athera_accounting.group_manager` | `group_user`, `account.group_account_manager` | + configuration, lock dates, year-end allocation |

Separation is by menus and groups; record-level access stays CE's ACL (a CE invoicing user can still read the entries of
their own invoices). Invoicing root keeps its CE groups. The CFO role (both managers) is A2's group that implies both.

## 3. Features
### 3a. Wizard *Kunci Periode* (`athera.accounting.lock.wizard`, Manager)
- Shows and sets the five CE lock dates for the current company; *Simpan* writes `res.company`.
- Hard lock: separate field, **confirmation dialog**, can only move forward (CE refuses going back; the wizard says so before saving).
- Link to *Pengecualian Kunci* = CE `account.lock_exception` list (read).
- Every change is tracked by CE in the company chatter (who, old → new); the wizard writes the company with `sudo()` because only Settings users may write companies, and only Accounting managers can open the wizard.
- CE behaviour kept: an entry dated in a locked period is posted on the first open date (not refused).

### 3b. Wizard *Alokasi Laba Tahun Lalu* (year-end, Manager)
- Input: fiscal year (default previous), destination lines (equity / current-liability account + amount; default one
  line on the company's *Retained Earnings Account* setting), journal (miscellaneous), date = last day of that fiscal year.
- Amount = that year's result (income − expense of posted lines) − what earlier allocation entries of that year already moved (only entries made by this wizard count; CE also books opening-balance differences on the current-year earnings account).
- Creates a **draft** entry: current-year-earnings account ↔ destination accounts; total of destination lines must equal the result (else refused).
- The wizard opens the new entry; locking the year afterwards is done in 3a (no automatic lock).

## 4. Relations and buttons
- `account.account` form: CE already has the journal-items smart button (not duplicated).
- Year-end entry ↔ fiscal year: field `athera_allocation_date_to` on the entry (shown on its form, filter *Year-end Allocations*, menu Closing → Allocation Entries); the wizard refuses a second non-cancelled entry for the same year and shows a button to the existing one.
- Header buttons only on the wizards (Simpan, Buat Jurnal, Batal); nothing duplicates CE's Post/Reset/Reverse.

## 5. Views, search and filter (added where CE lacks them)
- Journal items: filters *Profit and Loss*, *Balance Sheet*; group-by *Account Type* (CE already has period filters, unreconciled, journal/partner/date group-bys and list totals).
- Journal entries: filters *To Review* (CE `review_state = todo`), *Anomalies*, *Year-end Allocations*; group-by *Review Status* (CE already has draft/posted, date periods, journal/state/date group-bys).
- Pivot + graph already exist in CE for both; the menu actions here open with `list,pivot,graph,form`.

## 6. Dashboard *Ikhtisar Akuntansi* (app home)
Kanban, one card per allowed company (`athera.accounting.overview`, created on first open, figures computed on read):
draft entries, entries to review, anomalies, the 5 lock dates, current-year result (opens a P&L graph per month), prior-year result not yet allocated.
Each card opens the filtered list/wizard. Figures also exposed for Insight (method `overview_figures()`).

## 7. Indonesian
English source strings (market-ready, standard point 8) with `i18n/id.po`; the UI shows Indonesian for `id_ID` users. Moved CE menus keep CE names (translated by CE's `id.po`).

## Menu tree
Akuntansi → Ikhtisar · Transaksi (Jurnal, Item Jurnal, Item Analitik) · Laporan (CE statement + tax folders; Athera
reports follow `account.menu_finance_reports` children that are accounting: laba rugi/neraca, GL/TB, PPh Final, FnB/retail tax recaps) ·
Penutupan (Kunci Periode, Alokasi Laba, Amankan Jurnal) · Konfigurasi (CE accounting + analytic config).
Invoicing keeps Customers, Vendors, Invoice Analysis and its Settings.

## Out of scope
Tax return workflow with review steps (Enterprise "Tax Returns"), fiscal-year records, consolidation.

## Checks (`make test`)
- Menus: root *Akuntansi* exists; CE entries/review/statement menus have it as ancestor; *Invoicing* no longer shows them; Athera report menus reachable for `group_user`.
- Access: Akuntansi user opens every menu action without error; a pure invoicing user cannot see the root.
- Views helper: for `account.move` and `account.move.line` actions list/pivot/graph/search load (`get_views`).
- 3a: set sale/purchase/tax/fiscal lock → CE refuses posting an invoice dated in the period; hard lock backwards refused; chatter message written.
- 3b: year 2025 income 1,000,000, expense 400,000 → draft entry 600,000 current-year earnings → laba ditahan; second run refused; destination total ≠ result refused.
- Overview counts = `search_count` of the filtered lists.

## Uninstall
`uninstall_hook` gives the moved CE menus back to their Invoicing parents before the root menu is deleted
(checked: state uninstalled, every moved menu back, 0 xmlids and 0 columns left).

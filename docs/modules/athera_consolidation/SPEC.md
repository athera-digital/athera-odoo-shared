# athera_consolidation — SPEC

Phase 6 step C.1 (`docs/PHASE6.md`, track C, gap 5). Group reporting for a corporate client that runs several companies
in one database: consolidated trial balance, laba rugi and neraca of a parent and its 100 %-owned subsidiaries, with
inter-company elimination and manual consolidation adjustments. Nothing is posted to any company's ledger: the
consolidation is a worksheet built from posted journal items. Depends `athera_l10n_id_reports` (and through it
`athera_gl_tb`, `account`). Menu inside the *Akuntansi* app of `athera_accounting` when installed, else under CE
*Invoicing → Reporting* *(default)*. Build defaults owner "ok default" 2026-12-22 (`docs/DECISIONS.md`).

## 1. Existing Odoo first (CE 20, image `20.0-0.20.0`)
| CE / Athera already has | Used as |
|---|---|
| CE multi-company (`res.company` parent / child, `company_ids` on users, company-dependent account codes) | Group members = companies; access = the user's allowed companies |
| `athera.gl.tb.report.trial_balance(date_from, date_to, company_id)` | Balance per account code per company (posted only, access check kept) |
| `athera.l10n.id.report._build` / P&L and BS layouts (SAK grouping by account type) | Same layout for the consolidated statements; one column per company + *Eliminasi* + *Penyesuaian* + *Konsolidasi* |
| Company partner (`res.company.partner_id`) on journal items | Inter-company items = items whose partner (commercial) is another member's partner |
| `l10n_id` chart (same codes in every company) | Lines match by account code (build default 2) |

New models only for what CE has no equivalent of: consolidation group (+ members), consolidation adjustment (+ lines).
No parallel ledger, no copied journal entries.

## 2. Users and access
Groups *(default)*: *Konsolidasi / Pengguna* (open reports of groups whose companies are all in their allowed
companies), *Konsolidasi / Manager* (implies Pengguna; groups, members, adjustments). Both require the accounting
reader rights of `athera_gl_tb`. A group is visible only when every member company is allowed to the user; the group
record belongs to the parent company.

## 3. Features
### 3a. Consolidation group
Name, parent company, member companies (parent always a member, at least one subsidiary), currency (must be the
company currency of every member: IDR, build default 2), ownership fixed at 100 % (shown, read-only), active. Checks:
a company may belong to several groups (sub-group + top group) but never twice in one group; members with a different
currency refused. Inter-company partners = the members' company partners (computed, shown).

### 3b. Investment elimination
Per subsidiary member: *investment account* code in the parent (e.g. 15x *Investasi pada entitas anak*) and the
subsidiary's *equity accounts* (default: account type *Equity*, excluding current-year earnings). The worksheet
eliminates the parent's investment balance against the subsidiary's equity balance at the report date; the difference
goes to one line *Selisih eliminasi investasi* (shown in equity, with a warning when not zero). Goodwill / purchase price
allocation is not computed (out of scope §8): when there is a difference the accountant books it as an adjustment.

### 3c. Inter-company elimination
For the period, items in member A whose partner is member B's company partner, on account types receivable, payable,
income, expense (and *Current Assets / Liabilities* accounts tagged *Antar perusahaan* *(default)*), are eliminated in
the *Eliminasi* column: balance-sheet types at closing balance, P&L types at period movement. **Mismatch report**: per
pair of members and per side (AR vs AP, revenue vs expense) the two amounts and the difference; a difference stays in
the consolidated figures (not forced to zero) and is flagged on the report and the overview.

### 3d. Consolidation adjustment
Manual, unposted worksheet entry per group and date (*Penyesuaian konsolidasi*): lines with account code, label, debit,
credit, optional member company; must balance; states draft / confirmed; only confirmed adjustments with a date in the
period enter the *Penyesuaian* column. Use: unrealised profit in inventory or fixed assets from inter-company sales,
goodwill, dividends, anything §3b/§3c does not cover. Copy button (*Salin ke periode berikut*) for recurring items.

### 3e. Reports
- *Neraca saldo konsolidasi*: per account code, columns per member, Eliminasi, Penyesuaian, Konsolidasi; drill-down
  to the member's journal items (CE list, filtered by company, account, period).
- *Laba rugi konsolidasi* and *Neraca konsolidasi*: layouts of `athera_l10n_id_reports`, compare period optional.
- *Rekonsiliasi antar perusahaan*: the mismatch report of §3c.
- Each as screen (client action like the existing reports), XLSX and PDF; JSON-2 methods on
  `athera.consolidation.report` (`trial_balance`, `profit_loss`, `balance_sheet`, `intercompany`) with the same access
  check, so Athera Insight can read them.

## 4. Relations and buttons
Group ↔ members (companies), adjustments. Smart buttons on group (Laporan, Penyesuaian, Selisih antar perusahaan).
Report lines → journal items of the member.

## 5. Views, search and filter
Group: list, form (members tab with investment and equity settings). Adjustment: list, form with lines; search by
group, date, state; filters *Draft*, *Bulan ini*, *Tahun ini*. Menus *Konsolidasi → Laporan* (Neraca saldo, Laba rugi,
Neraca, Rekonsiliasi antar perusahaan), *Penyesuaian*, *Konfigurasi → Grup konsolidasi*.

## 6. Dashboard
App card / overview per group: consolidated revenue and net profit this year, total assets, inter-company mismatch
total, draft adjustments. `overview_figures()` per group for Insight.

## 7. Indonesian / market-ready
Checked 2026-12-22 (sources in `REFERENCES.md`):
- **PSAK 110** (ex PSAK 65, IFRS 10; IAI renumbering 01-01-2024): consolidation by control; combine like items of
  parent and subsidiaries; eliminate the parent's investment against its share of each subsidiary's equity; eliminate
  in full intra-group balances, income, expenses and unrealised profit in assets. This module does the combination,
  investment and balance / income / expense elimination; unrealised profit via adjustments (§3d).
- **SAK EP** (from 01-01-2025, replaces SAK ETAP) Bab 9 *Laporan keuangan konsolidasian dan laporan keuangan
  tersendiri*: same procedure for private entities. **SAK EMKM** has no consolidation; UMKM groups only use it for
  management reporting.
- Consolidated statements are not a tax return: each company still files its own SPT (no fiscal consolidation in
  Indonesia); no tax logic in this module.
Amounts IDR without decimals, dates `dd/mm/yyyy` Asia/Jakarta. English source strings + `i18n/id.po`; manifest
complete, `static/description/` (icon, `index.html`), `GUIDE.md`; no hard-coded company values; clean uninstall.

## 8. Out of scope (PHASE6 gap 7)
Partial ownership and non-controlling interest, foreign-currency translation, associates / equity method, goodwill
and purchase price allocation, automatic mirroring of inter-company invoices / bills, consolidated cash flow, posting a
consolidation journal into a ledger company, different charts of accounts per member (code mapping).

## Checks (`make test`)
Group validation (parent member, no duplicate, currency mismatch refused); trial balance = sum per code of two and
three companies; investment vs equity elimination and difference line; AR / AP and revenue / expense elimination
between members; mismatch listed when one side is missing; non-member partner never eliminated; only confirmed,
balanced adjustments in the period count; consolidated P&L net profit = sum of member profits − eliminated
inter-company margin; balance sheet balances (assets = liabilities + equity) after elimination; access (user missing
one member company sees neither the group nor its report, JSON-2 refused); XLSX / PDF render; overview figures; view
helper (views and menus load as Pengguna / Manager); clean uninstall; `id_ID`.

## Build notes (C.2, 2026-12-22)
- Odoo 20 account codes are stored per **root company** (`code_store` company-dependent, read through
  `company.root_id`): member balances are read with `with_company(member)`; reports never rely on `env.company`.
  Members must be root companies (branches refused, included with their main company).
- Investment elimination uses the parent's items on the investment account up to the report date; when several
  subsidiaries share the account, only items with that subsidiary as partner (GUIDE step 2).
- Unmatched inter-company amounts go to pseudo lines `IC-LABARUGI` (other expense) / `IC-NERACA` (current liability)
  and `INV-SELISIH` (equity), so every worksheet column still balances.
- Record rules are global rows in `ir.access.csv` (Odoo 20 has no `ir.rule` model).
- Not built from §3e: drill-down from a report line to journal items (QWeb report, no client action) and a comparison
  period; both can come later without a model change.

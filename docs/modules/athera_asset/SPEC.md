# athera_asset — SPEC

Phase 5 step A5 (`docs/PHASE5.md`, track A). App **Aset**: fixed-asset register with a commercial depreciation board
(posted to journals) and an Indonesian fiscal depreciation schedule (report only, PMK 72/2023), assets created from
vendor-bill lines, disposal/sale and value changes. Enterprise has this in `account_asset`; CE 20 has none of it.

## 1. Existing Odoo first (CE `account` 20, image `20.0-0.13.0`)
| CE already has | Used as |
|---|---|
| Account type `asset_fixed` (Fixed Assets) | Category asset accounts are chosen among them (domain, not enforced) |
| Vendor bill lines (`account.move.line`, `balance`, `account_id`) and `account.move._post` / `button_draft` | A posted bill line on a category's asset account creates the asset; resetting the bill removes draft assets |
| `account.move` + `account.journal` (miscellaneous) | Depreciation, disposal and change entries are ordinary posted entries; the Accounting app owns them |
| Lock dates (CE) | Respected as is: an entry in a locked period goes to the first open date |
| `res.company.fiscalyear_last_month` | Fiscal-year boundaries for the fiscal schedule and declining balance |
| Customer invoices | Sale of an asset = draft customer invoice made by the disposal wizard |
| CE cron `_autopost_draft_entries` (posts draft entries with `auto_post`) | **Not used**: a 20-year asset would leave 240 draft entries that fill the Accounting app's *draft entries* count; the board keeps its own lines and an Athera cron posts the due ones |

New models and reason: `athera.asset.category`, `athera.asset`, `athera.asset.line` (commercial board), `athera.asset.fiscal.line`
(fiscal schedule per tax year), `athera.asset.change` (value-change history), wizards dispose/change, overview. CE has no asset model.
New fields on CE: `account.move.athera_asset_id` (entry made for an asset), `account.move.athera_bill_asset_ids` (assets from a bill).

## 2. Users and access
| Group | Implies | Can |
|---|---|---|
| *Aset / Pengguna* `athera_asset.group_user` | `account.group_account_readonly` | Assets: create, confirm, post due depreciation, dispose, change; read categories and reports |
| *Aset / Manajer* `athera_asset.group_manager` | `group_user` | + categories (accounts, methods), set an asset back to draft |

Entries are created with `sudo()` after the group check, so an asset user needs no Accounting rights. Admin is in *Manajer*.

## 3. Features
### 3a. Category (`athera.asset.category`, per company)
Name, fiscal group (*Kelompok 1–4*, *Bangunan Permanen*, *Bangunan Tidak Permanen*, *Bukan Objek Penyusutan Fiskal*),
commercial method (straight line / declining balance) and useful life in months, accounts (asset, accumulated depreciation,
depreciation expense, disposal gain/loss), journal, *Create from bill* (no / draft / confirmed).
Button *Buat Kategori Fiskal Indonesia* (category list, Manager) creates the six fiscal groups for the current company with
their PMK useful lives; accounts are left empty (no hard-coded COA codes; an asset cannot be confirmed until they are set).

Fiscal table (PMK 72/2023, checked 2026-12-19): months 48/96/192/240 for kelompok 1–4 (straight line 25/12.5/6.25/5 %,
declining 50/25/12.5/10 %); permanent building 240 (or its real life, set on the asset), non-permanent 120; buildings straight line only.

### 3b. Asset (`athera.asset`)
Name, code, category, partner, acquisition date, depreciation start (first day of the acquisition month; editable),
cost, salvage value, method + months (from category), fiscal group/method/months (from category; fiscal salvage = 0),
opening accumulated depreciation (commercial and fiscal) for assets taken over at go-live, state
`draft → running → closed / disposed`, chatter.

Header buttons: *Konfirmasi* (draft; checks accounts, builds both schedules), *Posting Penyusutan s.d. Hari Ini* (running),
*Ubah Nilai* and *Lepas / Jual* (running), *Kembalikan ke Draft* (Manager, only without posted lines; confirmation).
Smart buttons: journal entries (count), source bill, value changes (count).

### 3c. Depreciation engine (one function for both schedules)
Input: restart month, book value to depreciate, method, annual rate, last month of life, company fiscal-year end.
- Straight line: book value ÷ remaining months, per month; the last month takes the rounding rest.
- Declining balance: for each fiscal year, `rate × book value at the start of that fiscal year (or at the restart) × months in
  that year ÷ 12`, spread evenly over its months; the last month of life takes the whole remaining value (*disusutkan sekaligus*).
- Rate = 12 ÷ months (straight line) or 2 × that (declining), so 48 months → 25 % / 50 %.
- The start month counts in full (PMK annex: July → 6/12 in the first year).
Commercial board = one line per month (date = month end); salvage value is never depreciated. Fiscal schedule = one line per
fiscal year (opening fiscal book value, fiscal depreciation, closing value) plus the commercial depreciation of that year and
the difference (*koreksi fiskal* = commercial − fiscal).

### 3d. Bill → asset
When a vendor bill is posted, each line whose account is the asset account of a category with *Create from bill* ≠ no creates
one asset (cost = line balance in company currency, acquisition date = bill date, partner = vendor, name = line label), draft or
confirmed. Resetting the bill to draft deletes its draft assets and is refused while one of them is running with posted lines
(message names the assets); a running asset without posted lines goes back to draft and is deleted.

### 3e. Posting
Daily cron and the header button post every unposted line with date ≤ today: entry *Dr depreciation expense / Cr accumulated
depreciation* in the category journal, `athera_asset_id` set. After the last line the asset is *closed*.

### 3f. Dispose / sell (wizard)
Date, *Jual* or *Hapus* (scrap), for a sale: customer, price, create a draft customer invoice (line on the disposal gain/loss account).
Lines of earlier months are posted; lines from the disposal month on are deleted (no depreciation in the disposal month, *default*).
Entry: *Dr accumulated depreciation (posted + opening), Dr disposal gain/loss (book value), Cr asset account (cost)*; with the sale
invoice crediting the same gain/loss account, its balance is the gain or loss. Fiscal: the fiscal line of that year records the
fiscal and the commercial book value at disposal; their difference is part of the fiscal correction. State → *disposed*,
confirmation dialog.

### 3g. Change value (wizard, history `athera.asset.change`)
Date (month), type and amount, optional new remaining months:
- *Penambahan (kapitalisasi)*: cost up, counterpart account chosen (e.g. payable clearing); counts for the fiscal schedule too.
- *Revaluasi naik*: cost up, counterpart = revaluation surplus account chosen; commercial only.
- *Penurunan nilai*: *Dr chosen expense account / Cr accumulated depreciation*; commercial only.
- *Ubah masa manfaat* only (amount 0).
Lines of earlier months are posted; unposted lines are rebuilt from that month with the engine (restart).

## 4. Relations and buttons
Bill ↔ asset (`athera_bill_asset_ids` smart button *Aset* on the bill; *Tagihan* on the asset), asset ↔ entries (`athera_asset_id`;
smart button on the asset, *Aset* button on the entry), asset → changes, category → assets (smart button with count).
`depends` = `account` only (no hard link to the Accounting app; entries appear there because they are ordinary entries).
No button duplicates CE's Post/Reset/Reverse on entries.

## 5. Views, search and filter
- Asset: list (totals on cost, accumulated, book value; optional columns), form, kanban (per state), pivot, graph (bar by category).
  Search: name, code, category, partner, bill; filters Draft / Running / Closed / Disposed, *From bill*, acquisition date (period);
  group-by category, fiscal group, state, acquisition month. Menu action default filter *Running*.
- Board lines: list (total), pivot, graph (line by month), calendar? no (dates are month ends). Filters posted / to post / due.
- Fiscal schedule: list, pivot, graph; filter by fiscal year, group-by fiscal group. Columns as in SPT Lampiran *daftar
  penyusutan*: group, method, acquisition month/year, cost, opening value, fiscal depreciation, closing, commercial, correction.
- Category: list, form.

## 6. Dashboard *Ikhtisar Aset* (app home)
Kanban, one card per allowed company (`athera.asset.overview`): running assets, cost, book value, depreciation this month and
this year, lines due but not posted, draft assets from bills. Each figure opens the filtered list. `overview_figures()` for Insight.

## 7. Indonesian / market-ready
English source strings + `i18n/id.po`; no client values; manifest complete, `static/description/` (icon, `index.html`), guide
`GUIDE.md`. Clean uninstall (fields on `account.move` removed by the ORM).

## 8. Out of scope
Pausing depreciation, multi-currency assets, one asset per unit of a bill line with quantity > 1 (one asset per line), fiscal
revaluation (PMK 79/2008), intangible amortisation, deferred revenue/expense (A5b), asset transfer between companies.

## Checks (`make test`)
Straight line 48 months: sum = cost − salvage, first line = cost/48 rounded; declining kelompok 1 from July: first fiscal year
= 50 % × cost × 6/12, last month takes the rest, total = cost; fiscal building rejects declining; opening accumulated depreciation
shortens the board; bill post → asset (draft / confirmed per category), smart-button counts both ways, bill reset deletes draft
assets and is refused with posted lines; cron/button posts due lines only, entry accounts and amounts, closed after last line;
dispose with sale → entry balances, invoice draft, gain/loss account balance = price − book value, later lines removed; change
(capitalise) rebuilds lines from the month and fiscal schedule, impairment commercial only; fiscal correction = commercial − fiscal
per year; views load (list, form, search, pivot, graph) for User; menus per group; overview figures. Uninstall clean.

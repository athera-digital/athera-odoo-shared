# athera_account_deferred — SPEC

Phase 5 step A5b (`docs/PHASE5.md`, track A). Feature of the **Akuntansi** app: deferred revenue and deferred (prepaid)
expense from invoice and bill lines. A line with a *start* and *end* date is moved to a balance-sheet account when the
invoice is posted and recognised month by month over that period. Enterprise has this in `account_accountant`; CE 20 has none.

## 1. Existing Odoo first (CE `account` 20, image `20.0-0.13.0`)
| CE already has | Used as |
|---|---|
| Chart templates carry `deferred_expense_account_id` / `deferred_revenue_account_id` per country (`l10n_id`: 11210040 *Biaya Dibayar Dimuka*, 28110030 *Pendapatan Diterima Dimuka*); CE has no field to receive them | Our company fields are filled from these template values on install and when a chart is loaded (no hard-coded codes) |
| Invoice/bill lines (`account.move.line`: `balance`, `account_id`, `analytic_distribution`) and `account.move._post` / `button_draft` | Posting creates the deferral; resetting removes it (refused once a month was recognised) |
| `account.move` + miscellaneous journal | The deferral entry and each monthly recognition are ordinary posted entries in the Accounting app |
| Lock dates (CE) | Respected as is (CE moves an entry in a locked period to the first open date) |
| CE cron `_autopost_draft_entries` | **Not used**, same reason as A5: a 24-month deferral would leave 24 draft entries in the *draft entries* count; own lines + Athera cron instead |

New models and reason: `athera.deferral` (one per deferred line: schedule, balance still deferred) and `athera.deferral.line`
(monthly recognition). CE has no deferral model. New fields on CE: `account.move.line.athera_deferred_start_date` /
`athera_deferred_end_date`, `account.move.athera_deferral_id` (entry made for a deferral), `account.move.athera_source_deferral_ids`
(deferrals from an invoice), company settings `athera_deferred_revenue_account_id`, `athera_deferred_expense_account_id`,
`athera_deferred_journal_id`, `athera_deferred_method`.

## 2. Users and access
Uses the Accounting app groups (`depends` = `athera_accounting`): *Akuntansi / Pengguna* reads deferrals and posts due
recognition; *Manajer* changes the settings. Deferrals are created and removed with `sudo()` from invoice posting/reset, so a
billing user only sets the two dates on a line. Accounting read-only (`account.group_account_readonly`) reads deferrals.

## 3. Features
### 3a. Settings (Accounting settings, Manager)
Deferred revenue account, deferred expense account, deferral journal (default: first miscellaneous journal), method:
*By months* (each month of the period gets an equal share; the start month counts in full, *default*) or *By days* (share =
days of the period in that month ÷ days of the period). Accounts come from the chart template when it names them.

### 3b. Dates on lines
Invoice, bill, credit note and refund lines get *Start* and *End* (optional columns in the lines list). Both or neither;
end ≥ start; the line's account must be an income or expense account (checked when posting).

### 3c. Posting an invoice / bill
For each product line with both dates, unless the whole period is in the invoice's accounting month (nothing to defer):
one `athera.deferral` (kind *revenue* for customer documents, *expense* for vendor documents; amount = line amount without tax,
in company currency, negative for credit notes/refunds), then
- **Deferral entry** on the invoice's accounting date: the line's balance is moved from its income/expense account to the
  deferred account (revenue: *Dr income / Cr deferred revenue*; expense: *Dr prepaid / Cr expense*).
- **Schedule**: one line per month of the period (date = month end), amounts by the method, the last month takes the rounding rest.
Analytic distribution and partner of the source line are copied to the income/expense side of every entry.
Missing settings → the invoice is not posted and the message names the setting.

### 3d. Recognition
Daily cron and the header button *Recognise up to Today* post every unposted line with date ≤ today: *Dr deferred revenue /
Cr income* (revenue) or *Dr expense / Cr prepaid* (expense). Months before the invoice date are recognised on the next run.
After the last line the deferral is *done*.

### 3e. Reset the invoice to draft
Deletes its deferrals and their deferral entries (set to draft, then deleted); refused while a month is recognised (message
names the deferrals; reverse those entries first).

## 4. Relations and buttons
Invoice ↔ deferrals (smart button *Penangguhan* with count on the invoice, *Faktur* on the deferral), deferral ↔ entries
(`athera_deferral_id`; smart button with count; button *Penangguhan* on the entry). Statusbar *running → done*. No button
duplicates CE's Post/Reset/Reverse on entries.

## 5. Views, search and filter
- Deferral: list (totals on amount, recognised, remaining; optional columns), form with chatter, kanban (per kind), pivot,
  graph (bar by account). Search: name, partner, account, invoice; filters Revenue / Expense, Running / Done, *Due to
  recognise*, start date (period); group-by kind, account, partner, state, start month. Menu actions default *Running*.
- Recognition lines: list (total), pivot, graph (line by month); filters recognised / to recognise / due, date (period);
  group-by deferral, account, month.

## 6. Dashboard
A *Deferrals* block on the Accounting overview card: deferred revenue and deferred expense still to recognise, recognition
lines due but not posted, recognised this month; each opens the filtered list. `athera.deferral.overview_figures()` for Insight.

## 7. Indonesian / market-ready
English source strings + `i18n/id.po`; no client values; manifest complete, `static/description/` (icon, `index.html`), guide
`GUIDE.md`. Clean uninstall (fields on CE models removed by the ORM).

## 8. Out of scope
Deferrals from journal entries or payments without an invoice, grouped monthly entries for all deferrals (one entry per
deferral per month), changing the period after posting (reset the invoice instead), multi-currency revaluation of deferrals.

## Checks (`make test`)
Months method 12 months: sum = line amount, each month = amount/12, rest in the last; days method Jan 15 – Mar 14: shares by
days, sum = amount; invoice post → deferral entry balances (income account 0 after it, deferred account = amount); credit
note → negative deferral; bill → prepaid expense; analytic copied; period inside the invoice month → no deferral; missing
settings → UserError; non-P&L account → UserError; cron/button recognise due lines only, deferral done after last; reset
removes deferral + entry, refused after a recognition; chart template fills the company accounts; smart-button counts both
ways; views load (list, form, search, pivot, graph) for User; overview figures. Uninstall clean.

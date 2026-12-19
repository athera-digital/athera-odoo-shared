# athera_budget — SPEC

Phase 5 step A6 (`docs/PHASE5.md`, track A). Own app **Anggaran** (owner 2026-12-19: budget is a separate module, not part
of Keuangan): budgets per period with lines per GL account and/or analytic account, a monthly split, budget vs actual,
theoretical amount, revisions and an overspend view. Enterprise has this in `account_budget`; CE 20 has none of it (only the
settings checkbox `module_account_budget`, an upgrade toggle).

## 1. Existing Odoo first (CE `account` + `analytic` 20, image `20.0-0.13.0`)
| CE already has | Used as |
|---|---|
| `account.move.line` (`balance`, `account_id`, `date`, `parent_state`) | Actual of a line with a GL account only: posted items of that account in the line's period |
| `account.analytic.line` (one per posted item × analytic account, `amount`, `general_account_id`, `date`, one column per plan via `plan._column_name()`) | Actual of a line with an analytic account (also with an account: filtered on `general_account_id`); timesheet costs count too, as in CE's analytic balance |
| `account.analytic.account` + plans, `account.account.internal_group` | Line targets; *income* accounts make a revenue line |
| `res.company.fiscalyear_last_month` | Default budget period (current fiscal year) |
| CE settings checkbox *Budget Management* (`module_account_budget`, Enterprise upgrade) | **Not used and not changed**: the app has its own menu; the checkbox stays CE's |

New models and reason (CE has no budget model): `athera.budget` (header, workflow, revisions), `athera.budget.line`
(planned amount per target and period, actual and theoretical stored for pivot/graph), wizard `athera.budget.generate` (monthly split),
`athera.budget.overview` (dashboard). New field on CE: none (smart button on the analytic account is a computed count).

## 2. Users and access
| Group | Implies | Can |
|---|---|---|
| *Anggaran / Pengguna* `athera_budget.group_user` | `account.group_account_readonly`, `analytic.group_analytic_accounting` | Read budgets and actuals; create and edit **draft** budgets |
| *Anggaran / Manajer* `athera_budget.group_manager` | `group_user` | + approve, close, revise, cancel, back to draft, delete draft/cancelled |

Actuals are read with `sudo()` restricted to the budget's company. Admin is in *Manajer*. Record rule: multi-company on budget and line.

## 3. Features
### 3a. Budget (`athera.budget`)
Name, company, period (date from/to, default current fiscal year), responsible user, notes, state
`draft → open → done`, plus `revised` and `cancelled`; chatter. Lines editable only in *draft*.
Header buttons: *Setujui* (draft → open; needs ≥ 1 line; Manager), *Selesai* (open → done; Manager), *Revisi* (open; Manager;
confirmation): copies the budget as a new draft named `<name> Rev N` with `origin_id`, original → *revised*; *Batalkan*
(draft/open; Manager; confirmation), *Kembalikan ke Draft* (open/cancelled; Manager), *Perbarui Realisasi* (open/done).
Delete only draft/cancelled. Smart buttons: *Analisis* (lines, count) and *Revisi* (count, both ways via `origin_id`); the
items behind an actual open from each line (*Realisasi*, 3b/4).

### 3b. Line (`athera.budget.line`)
Budget, GL account (optional), analytic account (optional; at least one of the two), date from/to (inside the budget period),
type *Biaya* / *Pendapatan* (default from the account: *income* → revenue, else expense; analytic-only → expense), planned
amount (positive), actual (stored), theoretical = planned × elapsed days ÷ period days (0 before the start, planned after the end;
stored at each refresh), variance = planned − actual, achievement % = actual ÷ planned, *overspent* = expense line with actual > planned
(or revenue line ending before today with actual < planned).

Actual (sign: expense = debit − credit, revenue = credit − debit), posted only, company of the budget:
- Account only: Σ `balance` of posted `account.move.line` with that account, date in the line period.
- Analytic (± account): Σ `amount` of `account.analytic.line` whose column of the account's plan = that account, date in period,
  and `general_account_id` = account when set; expense → `−amount`, revenue → `amount`.

### 3c. Refresh of actuals
Stored so pivot/graph can aggregate. Refreshed by: *Perbarui Realisasi* (budget), daily cron (open budgets), and every menu
action that opens lines or the overview (server action refreshes open budgets of the allowed companies, then returns the
window action). One grouped query per budget (no per-line search).

### 3d. Generate monthly lines (wizard *Isi Baris Bulanan*, draft budgets)
Accounts (many), analytic accounts (many, optional), total per target, months from the budget period. Creates one line per
target (account × analytic, or each alone) per month; amount = total ÷ months rounded to the currency, the last month takes the
rest. Existing lines are kept.

## 4. Relations and buttons
Budget ↔ revisions (`origin_id` / `revision_ids`), budget → lines, line → journal items (*Realisasi* button opens the posted items
or analytic lines that make the actual), analytic account → budget lines (smart button *Anggaran* on the CE analytic account
form, count). `depends` = `account` (analytic comes with it). No hard link to Keuangan or Akuntansi; no button duplicates CE.

## 5. Views, search and filter
- Budget: list (totals planned/actual), form (lines inline with totals; *Realisasi* per line), kanban (per state, progress bar
  actual ÷ planned), pivot, graph. Search: name, responsible, company; filters Draft / Open / Done / Revised / Cancelled, period;
  group-by state, responsible. Menu default filter *Open*.
- Line: list (totals; optional columns theoretical, variance, %), pivot (rows account/analytic, columns month; measures
  planned, actual, theoretical, variance), graph (bar planned vs actual by month). Search: budget, account, analytic account;
  filters Expense / Revenue / *Overspent* / budget open / this year; group-by budget, account, analytic account, type, month.
- Wizard form.

## 6. Dashboard *Ikhtisar Anggaran* (app home)
Kanban, one card per allowed company (`athera.budget.overview`): open budgets, planned and actual this year (open + done
lines whose period overlaps this year), % used, overspent lines, draft budgets. Each figure opens the filtered list.
`overview_figures()` for Insight.

## 7. Indonesian / market-ready
English source strings + `i18n/id.po`; no client values; manifest complete, `static/description/` (icon, `index.html`), guide
`GUIDE.md`. Clean uninstall (no column on CE tables).

## 8. Out of scope
Committed amount from confirmed purchase orders and the PO overspend warning (possible glue `athera_budget_purchase`,
`auto_install` with `purchase`), budget entry inside the P&L report (Enterprise *financial budget*), multi-currency budgets,
quarterly/yearly generation (monthly only; lines can be entered by hand for any period), approval levels (B1 Approvals).

## Checks (`make test`)
Account-only line: actual = posted expense items in period (draft and out-of-period ignored); revenue line sign; analytic-only
line from analytic lines of a posted bill with a 60/40 distribution (actual = 60 %); account + analytic filters both;
theoretical before/inside/after period; wizard 12 months: sum = total, last month takes the rest; workflow: approve without lines
refused, revise → new draft `Rev 1` + original *revised* + smart-button counts both ways, lines readonly when open, delete
open refused; refresh by button and cron; overspent filter; User cannot approve (AccessError); analytic smart-button count;
view helper (list/form/search/pivot/graph load, menu actions open as User); overview figures.

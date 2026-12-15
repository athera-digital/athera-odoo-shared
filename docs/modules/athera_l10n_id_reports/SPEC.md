# athera_l10n_id_reports — SPEC

Indonesian profit and loss (*Laporan Laba Rugi*) and balance sheet (*Laporan Posisi Keuangan / Neraca*) for Odoo 20 Community. CE has none: `account_reports` is Enterprise.

## Scope
- Source: posted journal items, company currency, via `athera.gl.tb.report.trial_balance` (same access check: `account.group_account_readonly` or `account.group_account_manager`, company must be one of the user's).
- Lines are grouped by `account.account.account_type` (no extra configuration per client).
- One comparison column: P&L = another period, balance sheet = another date.
- Output: screen (QWeb HTML report), XLSX, JSON-2 API (`athera.l10n.id.report/profit_loss`, `/balance_sheet`).
- Menu: Accounting → Reporting → *Laba Rugi & Neraca*.

## Layout
| Report | Section / total | Account types |
|---|---|---|
| Laba rugi | Pendapatan Usaha | `income` |
| | Beban Pokok Pendapatan | `expense_direct_cost` |
| | **Laba Kotor** | Pendapatan Usaha − Beban Pokok |
| | Beban Usaha | `expense`, `expense_depreciation` |
| | **Laba Usaha** | Laba Kotor − Beban Usaha |
| | Pendapatan Lain-lain | `income_other` |
| | Beban Lain-lain | `expense_other` |
| | **Laba (Rugi) Bersih** | Laba Usaha + Pendapatan Lain − Beban Lain |
| Neraca | Aset Lancar | `asset_cash`, `asset_receivable`, `asset_current`, `asset_prepayments` |
| | Aset Tidak Lancar | `asset_fixed`, `asset_non_current` |
| | **Total Aset** | |
| | Liabilitas Jangka Pendek | `liability_payable`, `liability_credit_card`, `liability_current` |
| | Liabilitas Jangka Panjang | `liability_non_current` |
| | **Total Liabilitas** | |
| | Ekuitas | `equity`, `equity_retained`, `equity_unaffected` + line *Laba (Rugi) Tahun Berjalan* |
| | **Total Liabilitas dan Ekuitas** | Total Liabilitas + Ekuitas |

Balance sheet: closing balances at the date; income and expense of the fiscal year up to that date form *Laba (Rugi) Tahun Berjalan*; results of earlier years sit on the `equity_unaffected` account (as in `athera_gl_tb`) until the client closes the year to retained earnings. `off_balance` accounts are left out.

## Checks (tests)
- P&L net = trial balance income − expense for the same period.
- Balance sheet: total assets = liabilities + equity, where equity includes this year's result (= P&L from fiscal year start).
- XLSX opens (openpyxl) with the expected header and last line; screen report renders; JSON-2 call with an API key returns 200; users without accounting access are refused.

## Out of scope (for now)
Cash flow statement, statement of changes in equity, notes, multi-company consolidation, foreign-currency revaluation, a custom line mapping per client.

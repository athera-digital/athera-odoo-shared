# athera_account_deferred — references (T4: feature reference only; Enterprise code never read)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-19 | Odoo 20 CE `account` (image `20.0-0.13.0`): chart templates `template_generic_coa.py` (`deferred_expense_account_id` → `prepayments`) and `l10n_id/models/template_id.py` (`deferred_expense_account_id` → `l10n_id_11210040` *Biaya Dibayar Dimuka*, `deferred_revenue_account_id` → `l10n_id_28110030` *Pendapatan Diterima Dimuka*); CE `res.company` has no such fields; `account.chart.template._post_load_data`, `_get_chart_template_data`, `ref` | Default accounts per country without hard-coded codes |
| 2026-12-19 | Odoo 20 CE `account`: `account.move._post`, `button_draft`, `_reverse_moves(cancel=True)`, `is_invoice` / `is_sale_document`, `account.move.line.analytic_distribution` | Hooks for create / cancel; analytic carried to the P&L side |
| 2026-12-19 | Accrual basis and matching of income and expense to the period they relate to (SAK: PSAK 201 presentation, PSAK 115 revenue recognised as the performance obligation is satisfied *over time*; numbering after the IAI 2024 renumbering) | Straight monthly recognition over the service period; prepaid expense as a current asset, revenue received in advance as a liability |
| 2026-12-19 | Odoo product knowledge: Enterprise *Accounting* lets a user set start/end dates on invoice lines and defers them on validation, by months or by days (no code) | Feature list only; models, fields and methods are our own |

# athera_budget — references (T4: feature reference only; Enterprise code never read)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-19 | Odoo 18.0 documentation *Budgets* (odoo.com/documentation/18.0/applications/finance/accounting/reporting/budget.html), public page | Feature list only: budget with period and lines per analytic account; generation of periodic budgets; states draft / open / revised / cancelled, delete only draft or cancelled, revision creates a "Rev" copy and marks the original revised; achieved = posted entries whose analytic distribution includes the account; theoretical amount by elapsed time; committed via purchase orders (out of scope here); budget report with drill-down to items |
| 2026-12-19 | Odoo 20 CE `analytic` + `account` (image `20.0-0.13.0`): `account.analytic.line` (`amount`, `general_account_id`, plan columns via `plan._column_name()`), `account.analytic.account._compute_debit_credit_balance`, `account.move.line.balance` / `parent_state`, settings `module_account_budget` (upgrade toggle only) | Actual computation; settings checkbox left untouched |
| 2026-12-19 | CE `analytic` tests on image `dev` (= main 6b24913): DB `ce_analytic_a6`, `-i analytic,account --test-tags /analytic` → 0 failed, 0 error(s) of 31 tests. CE `account` tests = A1.1 run on the same image (0 failed of 1242) | A6.1 check |

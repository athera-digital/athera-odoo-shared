# athera_finance — references (T4: feature reference only, no code copied; Enterprise code never read)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-19 | Odoo 20 CE `account` in image `athera-odoo:20.0-0.13.0`: `account.payment` (states, `is_matched`, `paired_internal_transfer_payment_id`), `res.company.transfer_account_id`, `action_account_payments_transfer`, journal dashboard, cash-flow analysis, ACL of `group_account_basic` | Re-used as public CE behaviour; menus re-parented |
| 2026-12-19 | Athera `athera_bank_statement_import`, `athera_bank_reconcile` (own modules) | Dependencies; menus moved, Finance access added |
| 2026-12-19 | Odoo product knowledge: Enterprise Accounting has bank/cash overview and internal transfers between bank journals (general product knowledge, no code) | That transfers are paired payments through a liquidity transfer account and that finance has its own overview |

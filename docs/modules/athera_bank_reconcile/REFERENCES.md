# athera_bank_reconcile — references (T4: feature reference only, no code copied, no dependency)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-16 | Odoo 20 CE `account` in our image `odoo:20.0-20261203`: `account.bank.statement.line` (`_seek_for_lines`, `_prepare_move_line_default_vals`, `_get_default_amls_matching_domain`, `is_reconciled` = suspense residual zero, `action_undo_reconciliation`) | Statement line = entry bank ↔ suspense; clearing = replacing the suspense line and calling `account.move.line.reconcile()`; candidate domain and undo reused as public CE behaviour |
| 2026-12-16 | Odoo Enterprise bank reconciliation (`account_accountant`, general product knowledge) | That users match lines to open invoices/payments or book write-offs, partial matches leave the rest open; not its code, field or method names |

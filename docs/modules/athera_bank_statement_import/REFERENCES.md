# athera_bank_statement_import — references (T4: feature reference only, no code copied, no dependency)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-16 | Odoo 20 CE `account` in our image `odoo:20.0-20261203`: `account.journal.message_new` calls `_import_bank_statement(attachments)` and expects `{"domain": ...}`; the method is defined only in Enterprise | The hook name and return shape for mail-in statements |
| 2026-12-16 | Odoo Enterprise `account_bank_statement_import*` (general product knowledge) | That a statement import refuses already-imported lines; not its code, field or method names |
| 2026-12-16 | SWIFT MT940 customer statement message (public format descriptions); BCA offers MT940 to business customers: https://www.bca.co.id/id/bisnis/solusi/cash-management/account-dan-liquidity/mt940 | Tags `:20: :25: :28C: :60F/M: :61: :86: :62F/M:` and the `:61:` layout |
| 2026-12-16 | BCA *Info Saldo dan Mutasi Rekening* (KlikBCA Bisnis: HTML/CSV export), Mandiri Cash Management (MT940/CSV/XLS) — web search found no published column layout | Need for CSV/XLSX with a user mapping. **Open:** bank presets once a real export sample is available |

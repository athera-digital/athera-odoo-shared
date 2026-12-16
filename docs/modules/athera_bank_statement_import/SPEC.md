# athera_bank_statement_import — SPEC

Phase 1 step 3 (`docs/PHASE1.md`). Odoo 20 CE calls `account.journal._import_bank_statement` but only Enterprise defines it; CE cannot read any statement file. This module imports bank statements (mutasi rekening) into `account.bank.statement` / `account.bank.statement.line`. Reconciliation is out of scope (step 3b, `athera_bank_reconcile`).

## Users and access
- Import: *Accounting → Accounting → Transactions → Import Mutasi Bank*, groups `account.group_account_user` and `account.group_account_manager`.
- Column mapping: tab *Import Mutasi* on the bank journal form (journal config = `account.group_account_manager`, as in CE).

## Formats
| Format | Detected by | Notes |
|---|---|---|
| MT940 (SWIFT) | content has a line starting with `:20:` | One `account.bank.statement` per `:20:` block. `:60F:`/`:60M:` = opening balance, `:62F:`/`:62M:` = closing balance, `:61:` = line (date, D/C/RC/RD, amount with `,` decimals, reference after `NTRF`-like 4-char code), `:86:` = label (lines joined). `:25:` digits must contain the journal's bank account digits when the journal has one. Currency in `:60F:` must equal the journal currency. |
| XLSX | file starts with `PK` | First sheet. |
| CSV | anything else | Encoding UTF-8 (BOM ok), fallback cp1252. Delimiter sniffed among `, ; tab \|`. |

### CSV/XLSX mapping (per journal, by header text, case-insensitive)
| Field | Default | Meaning |
|---|---|---|
| Tanggal | `Tanggal` | required |
| Keterangan | `Keterangan` | required, becomes the line label |
| Jumlah | empty | signed amount; a `CR`/`K` suffix = in, `DB`/`DR`/`D` suffix = out |
| Debet / Kredit | `Debet` / `Kredit` | used when Jumlah is empty: amount = Kredit − Debet (money in is Kredit, bank's view) |
| Saldo | `Saldo` | optional; gives start/end balance |
| Referensi | empty | optional, stored as the line reference |
| Format tanggal | `%d/%m/%Y` | also `%d-%m-%Y`, `%Y-%m-%d`, `%d/%m/%y` |
| Pemisah desimal | `.` | `.` = `1,234.56`, `,` = `1.234,56` |

The header row is the first row containing the Tanggal header (rows above it — bank name, account info — are ignored). After it: a row with an empty date cell and no amount is skipped (blank or footer); a row whose date does not parse but has an amount is an error naming the row. A file sorted newest first is reversed. One statement per file, named after the file; with Saldo: start = first balance − first amount, end = last balance.

## Duplicates
1. Same file content (SHA-256) already imported into the same journal → refused, naming the earlier import date.
2. Each line gets a key = SHA-256 of journal, date, amount, label, balance and its occurrence number among identical lines in the file. Lines whose key exists in the journal are skipped.
3. If every line is skipped → refused ("semua baris sudah pernah diimpor").

Each import is logged in `athera.bank.statement.import` (journal, file name, SHA-256, statements, lines created, lines skipped).

## Entry points
- Wizard (journal, file) → creates the statements and opens the created lines.
- `account.journal._import_bank_statement(attachments)` (CE's hook for mail to the journal alias) → same import per attachment, returns `{"domain": [("id", "in", line ids)]}`.

## Checks (`make test`)
- MT940 sample: 2 statements, lines, amounts, opening/closing balances; wrong account or currency refused.
- CSV sample with debit/credit columns and a header block; XLSX sample with signed amount + `CR/DB` suffix; newest-first file reversed; balances.
- Same file again → refused; overlapping file → only new lines; only-duplicate file → refused.
- Bad date with amount → error naming the row; user without accounting rights → access refused.
- Mail hook returns the created lines.

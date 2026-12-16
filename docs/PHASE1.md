# Phase 1 — release-1 localisation audit and plan

Product brief: athera-infra `docs/DECISIONS.md` section F (Phase 1, Indonesian localisation, T4/T10).
Audit of Odoo 20 CE in image `athera-odoo:20.0-0.7.0`, done 2026-12-15 by reading the module sources in the container.

## Audit — what CE already gives

| Module | Gives | Notes |
|---|---|---|
| `l10n_id` (auto-installs with `account`) | Chart of accounts (200 accounts, Indonesian names), tax groups, fiscal positions (Domestic, Foreign Trade, Pemungut PPN), QRIS on bank accounts and invoices | `id.po` translation present |
| `l10n_id` taxes | PPN "12%" non-luxury computed at 11% (DPP nilai lain 11/12 folded into the rate), 12% luxury, 20% PPnBM (STLG), 0% / export / exempt, Pemungut PPN and WAPU groups, legacy 11% | Rates to be checked against the DJP rules in force before selling (DECISIONS F) |
| `l10n_id_efaktur_coretax` | e-Faktur XML export for Coretax: product codes, UoM codes, partner NPWP/NIK fields, e-Faktur document per batch, download controller | Has its own tests incl. a sample XML |
| `l10n_id_pos`, `l10n_id_pos_self_order_qris` | QRIS payment method at POS and self-order | QRIS goes through **qris.online** only (`https://qris.online/restapi/qris/`), needs a merchant API key + MID per bank account |
| `l10n_account_withholding_tax` | Generic withholding on bills/payments | Candidate base for PPh 23 / 4(2) later (release 2, e-Bupot); not in release 1 |

## Gaps for release 1

| Gap | Why | Proposed Athera module | Size |
|---|---|---|---|
| Laba rugi + neraca in Indonesian | `account_reports` is Enterprise; CE has no P&L / balance sheet. We already have GL/TB (`athera_gl_tb`) | `athera_l10n_id_reports`: P&L and balance sheet from `account_type` of the posted lines, period + comparison, screen + XLSX, reusing the `athera_gl_tb` query | M |
| Bank statement import | CE `account` calls `_import_bank_statement` but defines it only in Enterprise; no CSV/OFX import | `athera_bank_statement_import`: CSV/XLSX mutasi rekening for the main Indonesian banks into `account.bank.statement.line` | M |
| Bank reconciliation | Matching UI is Enterprise (`account_accountant`); CE 20 has only `account.move.line.reconcile()` and the suspense account (checked 2026-12-16) | `athera_bank_reconcile` (step 3b) | M |
| PPh Final UMKM | No module | `athera_l10n_id_pph_final`: monthly gross revenue × rate, report + optional tax entry; rules checked against DJP at build time | S |

## Plan (one check per step)

| Step | Work | Check |
|---|---|---|
| 1 ✅ 2026-12-15 | Run CE `l10n_id*` tests on our image | `--test-tags /l10n_id,/l10n_id_efaktur_coretax,/l10n_id_pos,/l10n_id_pos_self_order_qris` on `20.0-0.7.0`, throwaway DB → 0 failed / 0 errors of 53 |
| 2 ✅ 2026-12-15 | `athera_l10n_id_reports` (SPEC first per T10, `REFERENCES.md` per T4) | `make test`: P&L net = TB income − expense; balance sheet assets = liabilities + equity + current-year result; XLSX opens |
| 3 ✅ 2026-12-16 | `athera_bank_statement_import`: MT940 + CSV/XLSX with per-journal column mapping (no bank presets until real samples exist). Reconciliation finding: CE 20 has no matching UI, only `account.move.line.reconcile()` + suspense account | `make test`: MT940 / CSV / XLSX samples → lines + balances; same file refused, overlap → only new lines, only-duplicate file refused |
| 3b ✅ 2026-12-16 | `athera_bank_reconcile`: match statement lines to open invoices/payments (amount, partner, reference) | `make test`: line + open invoice → reconciled, suspense cleared → 0 failed / 0 errors of 50 (10 new) |
| 4 ✅ 2026-12-16 | `athera_l10n_id_pph_final` (PP 55/2022 jo. PP 20/2026, checked against DJP FAQ 2026-12-16) | `make test`: sample 300/250/100 m, individual → tax 0 / 250,000 / 500,000 (year 750,000 = DJP example); 0 failed / 0 errors of 58 |
| 5 ✅ 2026-12-16 | Release-1 demo scenario = `scripts/demo/release1.py` (odoo shell, company "PT Demo Athera"); 5a local ✅, 5b `v0.8.0` deployed ✅, 5c on `demo_prod` ✅ | Script prints `CHECK ok` for: invoice with PPN → e-Faktur XML, POS order paid by QRIS (statis; dynamic QRIS mocked locally), bank CSV import → invoice paid, neraca balanced, laba rugi, PPh Final |
| 6 | FnB vertical (separate plan) | Demo scenario purchase → POS → reports (Phase 1 exit criterion) |

# athera_l10n_id_pph_final — SPEC

PPh Final UMKM 0.5 % (PP 55/2022 as amended by PP 20/2026, see `REFERENCES.md`) for Odoo 20 Community: monthly turnover, tax, and a draft journal entry. Decisions: odoo-shared `docs/DECISIONS.md` 2026-12-16.

## Settings (per company, edited in the wizard)
- Taxpayer type: *Orang pribadi* / *Perseroan Perorangan* / *Koperasi* / *Badan lama (sisa fasilitas PP 55/2022)*.
- Facility start year (required); end year: none for individual and PT Perorangan, start + 3 for Koperasi (computed), entered for *Badan lama*.
- Journal (misc), expense account, payable account for the draft entry.
- Turnover outside the system per company and year (model `athera.pph.final.year`, menu Accounting → Configuration → *Omzet PPh Final di Luar Sistem*).

## Calculation (`athera.pph.final.monthly(year, company_id)`, also JSON-2)
- Access as `athera_gl_tb` (`_check_reader`): accounting read access and the company.
- Monthly turnover = posted `income` lines, credit − debit, company currency, Jan–Dec of `year`.
- Individuals: Rp500 m exemption applied cumulatively over the Odoo turnover; the tax base of a month is the part above what is left of the exemption. Other types: tax base = turnover. Negative months (returns above sales) → tax base 0.
- Tax = tax base × 0.5 %, rounded with the company currency.
- Warnings (never change the numbers): settings missing; year outside the facility period; last year's turnover (Odoo + outside) above Rp4.8 bn; this year's cumulative turnover (Odoo + outside) above Rp4.8 bn (next year not eligible).
- Turnover outside the system counts toward the Rp4.8 bn tests only, not toward the Rp500 m exemption.

## Output
- Wizard Accounting → Reporting → *PPh Final UMKM*: year, company, settings; buttons *Tampilkan* (QWeb HTML), *XLSX*, *Buat Jurnal Draft* (month).
- Draft entry: date = last day of the month, Dr expense / Cr payable = that month's tax, ref `PPh Final UMKM YYYY-MM`; refused when tax is 0, settings are missing, or a non-cancelled entry with the same ref exists for the company.

## Checks (tests)
- Fixed sample, individual: Jan 300 m, Feb 250 m (minus 0 return), Mar 100 m, other income 40 m ignored → bases 0 / 50 m / 100 m, tax 0 / 250,000 / 500,000, year 750,000.
- PT Perorangan: same sample taxes every month from the first rupiah.
- Warnings: Koperasi past start + 3, previous year > Rp4.8 bn incl. outside turnover, cumulative > Rp4.8 bn.
- Draft entry amounts/accounts/date; duplicate refused; zero refused. XLSX opens; screen renders; no accounting access refused; JSON-2 200.

## Out of scope
Billing code / e-Bupot / SPT Masa, Surat Keterangan management, aggregation of spouse or other businesses (only the manual yearly figure), separating pekerjaan-bebas income in Odoo, multi-currency.

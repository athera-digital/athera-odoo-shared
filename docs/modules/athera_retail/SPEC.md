# athera_retail — SPEC

Retail additions to Odoo 20 CE for the retail vertical (Phase 1 step 7, `docs/RETAIL.md`). Rules: `REFERENCES.md`; decisions: `docs/DECISIONS.md` 2026-12-16.

## What it is for
A PKP shop (pedagang eceran) issues receipts to end consumers without the buyer's identity. These sales are not reported one e-Faktur per receipt: Coretax takes them as a monthly recap ("faktur pajak digunggung", SPT Masa PPN lampiran I.A.5 / I.A.9 / I.B). CE `l10n_id_efaktur_coretax` only exports invoices, so POS receipts have no recap. Invoiced POS orders keep using CE e-Faktur.

## Recap (`athera.retail.report.ppn_digunggung(year, month, company_id=None, config_ids=None)`, JSON-2 too)
- Access as `athera_gl_tb._check_reader`. Company currency must be IDR.
- Orders: POS orders of the company in state *Paid* or *Posted*, `date_order` inside the month in the user's time zone (default Asia/Jakarta), of the chosen shops (POS configs; default all). Orders invoiced on their own (`is_singly_invoiced`) are left out and counted.
- One row per day × shop × transaction code × goods/services (A/B, `service` products = B; a negative-price line — promotion / discount, a service product in CE — follows the goods of its order with the same taxes) × luxury flag × STLG rate. Refund orders (negative lines) net into the row of the day they are made.
- Transaction code per line from its taxes, mirroring CE `l10n_id_efaktur_coretax` tax groups: non-luxury / luxury / default / STLG group → `Normal` (I.A.5); zero-rated group (`l10n_id_tax_group_0`) → `07` (I.A.9); exempt group → `08` (I.A.9); no PPN tax → `NoVAT` (I.B). Lines taxed with the VAT-collector group are left out with a warning (they need a normal tax invoice).
- Amounts in whole rupiah, as the DJP converter v1.2: `TaxBaseSellingPrice` = Σ line amounts excluding tax (recomputed from price × qty × (1 − discount) with the line taxes, so refunds are negative); `OtherTaxBaseSellingPrice` = round(11/12 × base) for the non-luxury group, else = base; `VAT` = round(other base × 12 %) except `NoVAT` = 0; `STLG` = round(other base × STLG rate). Also per row: tax booked by POS (Σ tax incl − tax excl) for checking.
- Buyer fields as the DJP sample: name `PENJUALAN <shop> <dd-mm-yyyy>`, id type `NIK`, id `0000000000000000`; serial `<shop id>-<yyyymmdd>-<n>`.
- Result: rows, totals (base, other base, VAT, STLG, booked tax), invoiced orders left out, warnings (negative rows, collector lines).

## XML (`athera.retail.report.ppn_digunggung_xml(...)`, same arguments)
- DJP template "Retail (Digunggung 1.A5, 1.A9, 1B)": root `RetailInvoiceBulk` (`xsi:noNamespaceSchemaLocation="schema.xsd"`), `TIN` = company NPWP (16 digits, else refused), `TaxPeriodMonth`, `TaxPeriodYear`, `ListOfRetailInvoice/RetailInvoice` with `TrxCode, BuyerName, BuyerIdOpt, BuyerIdNumber, GoodServiceOpt, SerialNo, TransactionDate, TaxBaseSellingPrice, OtherTaxBaseSellingPrice, VAT, STLG, Info` in that order.
- Refused when there are no rows or a row is negative (returns exceeding sales that day: correct in Coretax by hand).

## UI
Accounting → Reporting → *PPN Digunggung (POS)*: year, month, shops → *Tampilkan* (QWeb HTML), *XLSX*, *XML Coretax*.

## Checks (tests)
- POS orders with PPN 12 % non-luxury goods and services, exempt goods, untaxed goods, one refund and one invoiced order → rows Normal/A, Normal/B, 08/A, NoVAT/A with the expected base, other base, VAT; invoiced order left out; other month empty.
- XML parses, element order and values match the DJP sample; NPWP not 16 digits refused; no rows refused.
- Shop filter; no accounting access refused; XLSX opens; screen renders; JSON-2 200.

## Out of scope
Uploading to Coretax, PPN facility codes 07/08 detail options, retail transactions outside POS, currencies other than IDR.

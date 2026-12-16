# athera_fnb — SPEC

Restaurant / café additions to Odoo 20 CE for the FnB vertical (Phase 1 step 6, `docs/FNB.md`). Rules: `REFERENCES.md`; decisions: `docs/DECISIONS.md` 2026-12-16.

## PBJT setup (company form, tab *FnB*)
- Fields: PBJT rate % (default 10), PBJT tax (many2one, set by the button); taxes made by the button are flagged `athera_is_pbjt`.
- Button *Buat pajak PBJT*: creates (once per company) the account *Utang PBJT* (`liability_current`), the tax group *PBJT* and the sale tax *PBJT x %* (percent, price excluded, repartition to *Utang PBJT*); later rate changes create a new tax, old documents keep theirs.
- Menu items and the service-fee product carry this tax; no PPN on food and drinks.

## PBJT recap (`athera.fnb.report.pbjt_monthly(year, company_id)`, JSON-2 too)
- Access as `athera_gl_tb._check_reader`.
- Per month: tax base = posted journal items whose `tax_ids` contain a tax flagged PBJT of the company (credit − debit), tax = posted lines with `tax_line_id` = a PBJT tax (credit − debit). Covers invoices and POS session entries alike.
- Screen (QWeb HTML) + XLSX from Accounting → Reporting → *Rekap PBJT & Food Cost*. Note under the table: DKI threshold Rp42 m/month (not enforced).

## Food cost (`athera.fnb.report.food_cost(date_from, date_to, company_id)`)
- Menu items = sellable products with a kit (`phantom`) BoM of the company.
- Per item: sale price (list price), BoM cost = Σ component qty × component cost (`standard_price`, AVCO) ÷ BoM quantity, food cost % = cost ÷ price.
- Period: sales = `income` balance, COGS = `expense_direct_cost` balance (posted), actual food cost % = COGS ÷ sales.
- Same screen/XLSX as the recap.

## Checks (tests)
- Button creates tax + account once; second click reuses them.
- Invoice with a menu item + the service-fee product (both PBJT) → recap base = food + service fee, tax = 10 % of it in that month; draft ignored; other taxes ignored. (POS with the CE preset service fee is checked end to end by the demo script `scripts/demo/fnb.py`.)
- Food cost of a sample BoM (2 components) = expected; period ratio = COGS/sales.
- XLSX opens; screen renders; no accounting access refused; JSON-2 200.

## Out of scope
PBJT e-filing/SSPD, threshold per region, recipes beyond kit BoMs, kitchen display.

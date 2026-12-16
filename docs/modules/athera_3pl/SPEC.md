# athera_3pl — SPEC

Warehousing / 3PL additions to Odoo 20 CE for the logistics vertical (Phase 1 step 8, `docs/LOGISTICS.md`). Sources: `REFERENCES.md`; decisions: `docs/DECISIONS.md` 2026-12-16.

## What it is for
A 3PL warehouse stores goods it does not own. CE already tracks them with the *Consignment* owner (`owner_id` on receipts, quants and deliveries) and keeps them out of valuation. CE has no way to bill the customer for storage and handling and no stock statement per customer. Part 1 (this step) adds both; part 2 (step 8.3) adds PPN besaran tertentu (code 05).

## Contract (`athera.3pl.contract`)
- Customer (= stock owner), warehouse, company (from the warehouse), start date, optional end date. Contracts of the same customer and warehouse must not overlap: a rate change = end the old contract, start a new one the next day.
- Storage: basis *per pallet per day*, *per m³ per day* or *per location per month*, rate (IDR, excl. tax), service product (its taxes go on the invoice), optional minimum storage charge per month.
- Handling rates (lines): direction *inbound* / *outbound*, basis *per order*, *per line*, *per unit* or *per pallet*, rate, service product.
- Access: Inventory managers edit; Inventory users and invoicing users read. Company rule on every model.

## Daily snapshot (`athera.3pl.snapshot`)
- One record per contract per day: pallets, m³, locations. Cron *3PL: snapshot stok harian* runs every day at 23:55 Asia/Jakarta and calls `take_snapshots()` (also a button): for each contract running that day, the customer's quants (`owner_id` = customer, quantity > 0) in internal locations of the warehouse:
  - pallets = number of distinct outermost packages (a carton inside a pallet counts once, as the pallet); stock not in a package adds no pallet;
  - m³ = Σ quantity × product volume, converted to m³ when the database uses ft³, 3 decimals;
  - locations = number of distinct locations.
- So storage is billed on the end-of-day stock: the day of receipt counts, the day of shipment does not (LOGISTICS open question, default).
- A second run on the same day updates that day's record. Inventory managers may correct or add a record by hand (e.g. a day the cron did not run).

## Monthly billing (`athera.3pl.billing.run(year, month, contract_ids=None, company_id=None)`, JSON-2 too)
- Access: *Invoicing* (`account.group_account_invoice`) and Inventory user. Company currency must be IDR.
- Period per contract = calendar month ∩ contract dates (mid-month start or end bills only those days).
- Refused, before anything is created, when a contract has no snapshot for a day of its period (the error lists contract and dates).
- Storage line (quantity × rate):
  - per pallet per day: quantity = Σ daily pallets;
  - per m³ per day: quantity = Σ daily m³, rounded to 2 decimals;
  - per location per month: quantity = highest daily locations × days in period / days in month, rounded to 2 decimals.
- Minimum charge: minimum × days in period / days in month (whole rupiah). When storage is lower, one more line *Kekurangan biaya minimum penyimpanan* for the difference (same product).
- Handling lines: done stock move lines with `owner_id` = customer, operation type *Receipt* (inbound) or *Delivery* (outbound) of the warehouse, done date inside the period (user time zone, default Asia/Jakarta). Internal steps of 2/3-step routes are not counted. Per order = distinct transfers; per line = distinct stock moves; per unit = Σ quantity in the product unit; per pallet = distinct outermost packages (inbound: destination package; outbound: source or destination package).
- Lines with quantity 0 are left out; a contract with nothing to bill gets no invoice.
- Result per contract: one draft customer invoice (journal = default sales journal, origin `3PL <contract> <yyyy-mm>`), with the detail XLSX (sheet *Ringkasan*, *Snapshot harian*, *Handling*) attached to the invoice, and a billing record (`athera.3pl.billing`: contract, period, invoice, amount).
- Re-run: a contract that already has a billing for that month whose invoice is not cancelled is skipped (listed as skipped). If the invoice was cancelled or deleted, the billing is made again.
- Returns `{"created": [...], "skipped": [...], "nothing": [...]}` (contract name, invoice name, amount untaxed).

## Stock statement (`athera.3pl.report.stock_statement(partner_id, date_from, date_to, warehouse_id=None, company_id=None)`, JSON-2 too)
- Access: Inventory user, company check. Warehouse optional (default: all warehouses of the company).
- Done move lines with `owner_id` = customer. *In* = from outside the warehouse's internal locations to inside; *Out* = inside to outside (deliveries, scrap, inventory losses); moves inside the warehouse are ignored.
- One row per product × lot: opening (all in − out before the start), in, out, closing = opening + in − out, unit. Totals per column. Dates in the user time zone.
- UI: Inventory → 3PL → *Laporan Stok Pemilik*: customer, period, warehouse → *Tampilkan* (QWeb HTML), *XLSX*.

## Checks (tests)
- Storage per pallet-day, m³-day, location-month; minimum charge line; handling per order / line / unit / pallet; contract starting mid-month bills only its days; another owner's stock and the warehouse's own stock are not counted; a second run creates no second invoice; after the invoice is cancelled the run bills again; a missing snapshot day refuses the run; overlapping contracts refused.
- Statement: opening + in − out = closing, closing = current quants; moves inside the warehouse ignored; other owner left out.
- XLSX attachment opens; screen renders; JSON-2 200; user without access refused.

## Out of scope (part 1)
PPN besaran tertentu (step 8.3), customer portal, rates in other currencies, peak-stock billing, extra services as automatic lines (add them to the draft invoice by hand).

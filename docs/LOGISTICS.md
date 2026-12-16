# Phase 1 step 8 — Logistics vertical (warehousing / 3PL): audit and plan

Scope (DECISIONS 2026-12-16): a warehouse that stores **customers' goods** (3PL). It receives and ships for each customer, and bills storage and handling. Trucking/ekspedisi and distribution are not in Phase 1.
Exit criterion (infra DECISIONS F, Phases): a demo scenario runs **inbound → storage → outbound → billing → reports** for a 3PL warehouse.
Vertical definition (F V3): onboarding questions and Excel templates belong to Phase 2. This step covers the Odoo side.

## What Odoo 20 CE already covers (image `20.0-0.10.0`, checked 2026-12-16)
| Need | CE module | Note |
|---|---|---|
| Goods owned by the customer, not by the warehouse | `stock` *Consignment* (`owner_id` on receipts, quants, deliveries) | `stock_account` leaves owned quants out of valuation (`_should_exclude_for_valuation`), so customer stock never reaches the 3PL's balance sheet |
| Shipping only the customer's own stock | `stock` picking `owner_id` → reservation restricted to that owner | |
| Locations, racks, bins, putaway rules | `stock` *Storage Locations*, putaway rules, *Storage Categories* (capacity by weight / product / package type) | |
| Pallets / cartons | `stock` *Packages* + package types (`stock.package`, `stock.package.type`) | Pallet = package of type "Pallet" |
| 2/3-step receipt and delivery (dock → stock, pick → pack → ship) | `stock` *Multi-Step Routes* | |
| Batch / wave picking | `stock` `stock.picking.batch` (in `stock` in 20.0) | |
| Dispatch: truck, driver, dock, load capacity | `stock_fleet` (vehicle + vehicle category on a batch, weight/volume check) | |
| Lots, serials, expiry (FEFO) | `stock`, `product_expiry` | |
| Shipping carriers, package weight | `stock_delivery` | |
| Cycle count / stock opname | `stock` physical inventory | Scanning app `stock_barcode` is Enterprise |
| Damaged goods | `stock` scrap with reasons | |
| Customer billing, PPh 23 withheld by the customer | `account` invoices; PPh 23 receivable as a manual payment difference / CE withholding | e-Bupot is release 2 (PHASE1.md) |
| e-Faktur | `l10n_id_efaktur_coretax`, transaction code per customer (`res.partner.l10n_id_kode_transaksi`, `05` = besaran tertentu in the list) | See gap 3 |
| P&L / BS, bank import + reconcile | release 1 (`athera_*`) | Done in steps 1–5 |

## Gaps
| # | Gap | Why it matters | Proposal | Size |
|---|---|---|---|---|
| 1 | Storage + handling billing | The 3PL's revenue. CE has no rate card and no billing run | `athera_3pl`: a contract per customer (owner) with rates: storage per pallet-day, per m³-day or per location-month (min. charge); handling in/out per order, line, unit or pallet; extra services (labelling, repacking) as manual lines. A daily stock snapshot per owner (pallets = packages, m³ = product volume × qty) plus a monthly billing run creates draft invoices with one line per charge and a detail sheet (XLSX) | L |
| 2 | Customer view of their stock | Customers ask "what do you hold for me?" every day | Release 1: monthly stock statement per owner (opening, in, out, closing per product/lot) on screen + XLSX + JSON-2 in `athera_3pl`. Portal access for customers comes later (not Phase 1) | M |
| 3 | PPN besaran tertentu (code 05) | Freight forwarding with freight charges is taxed at 10 % × 11/12 × 12 % = 1.1 % of the amount billed (PMK 71/2022 as amended by PMK 11/2025). CE has no such tax, and its Coretax XML always writes DPP 11/12 and 12 % | `athera_3pl`: a "PPN Besaran Tertentu 1,1 %" sales tax in the PPN group + Coretax XML lines for code-05 invoices (DPP / VAT values checked against the DJP template and a Coretax import at build time). Normal storage/handling stays code 04 | M |
| 4 | SKUs per customer | Many customers, thousands of SKUs | CE product category per customer + owner on every move; no new model | — |
| 5 | Mobile scanning (receive, pick, count) | Faster floor work | Not in release 1 (Enterprise `stock_barcode`); CE lists + XLSX import | — |
| 6 | Customer order intake by API/EDI | Large customers send orders by file/API | Not in release 1: customer sends XLSX, the team imports deliveries; JSON-2 API is available | — |

## Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| 8.1 ✅ 2026-12-16 | Run CE tests of `stock`, `stock_account`, `stock_fleet`, `stock_delivery`, `l10n_id_efaktur_coretax` on our image | Throwaway DB `test_3pl` (+ `l10n_id`) on `20.0-0.10.0` → 0 failed / 0 errors of 1047 |
| 8.2 ✅ 2026-12-16 | `athera_3pl` part 1: contracts, daily snapshot, monthly billing run → draft invoices + XLSX detail; stock statement per owner (SPEC + REFERENCES in `docs/modules/athera_3pl/`) | `make test`: pallet-day / m³-day / location-month storage, min. charge, handling per order/line/unit/pallet, mid-month start, owner isolation, re-run makes no duplicates, statement opening + in − out = closing — done: 0 failed / 0 errors of 81 (11 new) |
| 8.3 ✅ 2026-12-16 | `athera_3pl` part 2: PPN besaran tertentu tax + Coretax XML for code 05 (PMK text and DJP template checked first) | `make test`: code-05 invoice → 1.1 % PPN, XML values match the template; code-04 invoice unchanged |
| 8.4 ✅ 2026-12-16 | Demo script `scripts/demo/logistics.py`, company "Gudang Demo Athera" (fictitious, PKP): 1 warehouse with racks + pallet storage categories, 2-step receipt / 3-step delivery; 2 customers (owners) with their SKUs and lots; inbound on pallets → putaway; wave pick + dispatch on a truck (`stock_fleet`); cycle count; month-end billing → invoices (one code 04, one with freight charges code 05) → e-Faktur XML; payment with PPh 23 withheld → bank import + match; stock statement; laba rugi + neraca show no customer stock | `CHECK ok` on a local throwaway DB |
| 8.5 ✅ 2026-12-16 | Release + run 8.4 on `demo_prod` | Tag deployed; `demo_prod` → all `CHECK ok` — done: `v0.11.0`, 28 `CHECK ok`, company "Gudang Demo Athera" |

## Open questions for the build (defaults used unless the owner says otherwise)
- Storage is billed on the **end-of-day** stock (not peak); the day of receipt counts, the day of shipment does not.
- Rates are in IDR without tax; the tax comes from the service product.
- One contract per customer per warehouse; a rate change starts a new contract version from a date.

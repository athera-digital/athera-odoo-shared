# Phase 1 step 7 — Retail vertical: audit and plan

Exit criterion (infra DECISIONS F, Phases): a demo scenario runs **purchase → POS → reports** for a shop (toko, minimarket, fashion store).
Vertical definition (F V3): onboarding questions, master-data + config templates, vertical module, ≥1 pilot. Onboarding questions and Excel templates belong to Phase 2 (Next.js onboarding); this step delivers the Odoo side.

## What Odoo 20 CE already covers (image `20.0-0.9.0`, checked 2026-12-16)
| Need | CE module | Note |
|---|---|---|
| Cashier with barcode scanner, cash control, refunds, receipts | `point_of_sale`, `pos_stock` | Refund = POS refund order, stock returns to the shop |
| Weighed / priced barcodes (scales) | `point_of_sale` barcode rules `weight`, `price` | Default nomenclature; GS1 via `barcodes_gs1_nomenclature` |
| Barcode labels / price tags | `product` *Print Labels* (`product.label.layout`) | Dymo + A4 sheets |
| Variants (size, colour) | `product` attributes + variants | |
| Price lists, member prices | `product` pricelists, POS pricelist per config | |
| Promotions, coupons, gift cards, member points | `loyalty` + `pos_loyalty` | Buy X get Y, % / amount off, points |
| Manual discounts | `pos_discount` | |
| Several shops | one warehouse + one POS config per shop; inter-warehouse transfers | `stock` multi-warehouse setting |
| Replenishment | `stock` reordering rules → `purchase_stock` RFQs | |
| Purchasing, receipts, vendor bills, landed costs | `purchase`, `purchase_stock`, `stock_account`, `stock_landed_costs` | Perpetual, AVCO per category |
| Expiry dates (food, cosmetics) | `product_expiry` (lots) | FEFO removal |
| Stock count (stock opname) | `stock` physical inventory (list + XLSX import) | Scanning app `stock_barcode` is Enterprise |
| Consigned stock (barang titipan) in stock | `stock` *Consignment* (owner on quants) | Settlement to the consignor is **not** in CE |
| Sales / margin per product, shop, cashier | `point_of_sale` POS analysis (`margin` on order lines) | |
| B2B buyer wants a tax invoice | POS order *Invoice* → `l10n_id_efaktur_coretax` | Done in release 1 |
| QRIS, bank import, P&L/BS, PPh Final | release 1 (`l10n_id*`, `athera_*`) | Done in steps 1–5 |

## Gaps
| Gap | Why it matters | Proposal | Size |
|---|---|---|---|
| PPN on POS sales without an invoice (PKP retailer) | A PKP shop owes PPN on every receipt; e-Faktur in CE only works from invoices, so walk-in sales have no PPN recap for the SPT Masa PPN | `athera_retail`: monthly recap of POS sales not invoiced (per day, shop, transaction code) on screen + XLSX + JSON-2 + Coretax XML (faktur pajak digunggung, PER-11/PJ/2025) | S |
| Consignment settlement | Shops pay consignors for what sold | Not in release 1 (default): track consigned stock with CE owner; settlement later | M |
| Mobile scanning for stock count | Faster opname | Not in release 1: CE count list + XLSX import | — |
| Marketplace sync (Shopee, Tokopedia, TikTok Shop) | Many shops sell online too | Not in Phase 1 (connector per marketplace, own API contracts) | L |

## Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| 7.1 ✅ 2026-12-16 | Run CE tests of `pos_stock`, `pos_loyalty`, `pos_discount`, `product_expiry`, `stock_landed_costs`, `l10n_id_pos`, `barcodes_gs1_nomenclature` on our image | Throwaway DB `test_retail` (+ `l10n_id`) on `20.0-0.9.0` → 0 failed / 0 errors of 305 (150 browser tours skipped: no Chrome in the image) |
| 7.2 ✅ 2026-12-16 | `athera_retail`: POS PPN recap + Coretax XML `RetailInvoiceBulk` (DJP template *Retail (Digunggung 1.A5, 1.A9, 1B)*; SPEC + REFERENCES in `docs/modules/athera_retail/`) | `make test` 0 failed of 69 (`test_gl_tb`): POS PPN goods/services, exempt, untaxed, refund, invoiced order → rows Normal/A 100,000 · 91,667 · 11,000, Normal/B, 08/A, NoVAT/A; XML element order as the DJP sample; XLSX, screen, JSON-2 |
| 7.3 ✅ 2026-12-16 | Demo script `scripts/demo/retail.py`, company "Toko Demo Athera" (fictitious, PKP): 2 shops (warehouses + POS configs); variants + barcodes; reordering rule → RFQ → receipt → bill; transfer to shop 2; POS: scan, weighed item, promotion, member points, QRIS (statis), refund; stock count; reports | Local throwaway DB → 34 `CHECK ok`: PPN digunggung Pusat I.A.5 DPP 162,000 · PPN 17,820, I.A.9 11,250, Cabang I.A.5 80,000; laba rugi 253,250 − HPP 135,000 − opname 3,000 = 115,250; stock valuation = GL; neraca balanced |
| 7.4 ✅ 2026-12-16 | Release + run 7.3 on `demo_prod` | `v0.10.0` deployed; `demo_prod` → 34 `CHECK ok`, company "Toko Demo Athera" (id 4) |

## Findings from 7.3 (2026-12-16)
- Promotion / manual discount lines in CE are negative-price **service** products → `athera_retail` 20.0.1.0.1 puts them in the goods/services row of the lines they discount (same taxes), else a promotion on goods made a negative services row and the XML was refused.
- CE 20 books a stock count difference only when the *Inventory adjustment* location has a valuation account; without it stock valuation ≠ GL stock account. Client onboarding: set it (l10n_id `66110130` Stock Variation), as the demo does.
- CE allows one cash payment method (and cash journal) per POS → one per shop.
- A session closed without the counted cash books the whole cash take as *Cash Difference Loss*.

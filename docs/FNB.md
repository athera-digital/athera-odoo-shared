# Phase 1 step 6 — FnB vertical: audit and plan

Exit criterion (infra DECISIONS F, Phases): a demo scenario runs **purchase → POS → reports** for a restaurant / café.
Vertical definition (F V3): onboarding questions, master-data + config templates, vertical module, ≥1 pilot. Onboarding questions and Excel templates belong to Phase 2 (Next.js onboarding); this step delivers the Odoo side.

## What Odoo 20 CE already covers (image `20.0-0.8.0`, checked 2026-12-16)
| Need | CE module | Note |
|---|---|---|
| Tables, floors, split/transfer bill, courses, kitchen order printing | `pos_restaurant` | Order printers (Epson ePOS by IP) are CE; the kitchen **display** (KDS) is Enterprise (`pos_preparation_display` not in CE) |
| QR menu / order at the table | `pos_self_order` | Pay at counter; online payment needs a payment provider |
| Recipes: selling a menu item consumes its ingredients | `mrp` + `pos_mrp` (kit = `phantom` BoM) | Components leave stock when the POS order is picked |
| Purchasing raw materials, receipts, vendor bills | `purchase`, `purchase_stock`, `stock_account` | Perpetual valuation, AVCO per product category |
| Waste / spoilage | `stock` scrap | |
| Loyalty, discounts | `pos_loyalty`, `pos_discount` | |
| Employees at the till | `pos_hr`, `pos_hr_restaurant` | |
| QRIS, bank import, P&L/BS, PPh Final | release 1 (`l10n_id*`, `athera_*`) | Done in steps 1–5 |

## Gaps
| Gap | Why it matters | Proposal | Size |
|---|---|---|---|
| Restaurant tax PBJT (ex-PB1) | Restaurants charge regional tax PBJT makanan/minuman (UU 1/2022 HKPD, max 10 %, rate per Perda), not PPN; CE has no tax report | `athera_fnb`: one-click PBJT tax + payable account per company, monthly PBJT recap (base, tax) on screen + XLSX | S |
| Service charge | Common (5–10 %) | **Covered by CE 20**: `pos.preset` service fee (percent, product, after discount); config only | — |
| Food cost | Owners want food cost % per menu item | Report in `athera_fnb`: BoM cost (current ingredient cost) vs sale price per menu item, and actual cost of goods sold vs sales per period | S |
| Kitchen display | KDS is Enterprise | Not in release 1: kitchen printers (CE) cover it | — |

## Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| 6.1 ✅ 2026-12-16 | Run CE tests of `pos_restaurant`, `pos_self_order`, `pos_mrp`, `purchase_stock` on our image | Throwaway DB `test_fnb` (+ `l10n_id`) on `20.0-0.8.0` → 0 failed / 0 errors of 444 |
| 6.2 ✅ 2026-12-16 | `athera_fnb`: PBJT setup + monthly recap, food-cost report (SPEC + REFERENCES first) | `make test`: POS order with preset service fee → PBJT on food + service fee, recap base/tax per month; food cost of a sample BoM |
| 6.3 ✅ 2026-12-16 | Demo script `scripts/demo/fnb.py`, company "Kedai Demo Athera" (fictitious): purchase ingredients → receipt → bill; menu with kit BoMs; POS restaurant order at a table with service charge + PBJT, paid by QRIS (statis); session close; reports | Local throwaway DB → 31 `CHECK ok`: ingredients consumed per BoM, AVCO valuation 530,160, food cost 24.19 %, PBJT 9,030 = *Utang PBJT*, neraca balanced |
| 6.4 ✅ 2026-12-16 | Release + run 6.3 on `demo_prod` | `v0.9.0` deployed; `demo_prod` → 31 `CHECK ok`, company "Kedai Demo Athera" |

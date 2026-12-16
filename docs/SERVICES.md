# Phase 1 step 9 — Services vertical (laundry): audit and plan

Scope (DECISIONS 2026-12-16, owner "ok default"): the phase-1 "services" vertical = **laundry** (kiloan + satuan, counter shop, optional pick-up/delivery), the example named in infra DECISIONS F V1. Other services (salon, cleaning, repair workshop) are not in Phase 1.
Exit criterion (infra DECISIONS F, Phases): a demo scenario runs **purchase → drop-off → processing → pick-up + payment → reports** for a laundry.
Vertical definition (F V3): onboarding questions and Excel templates belong to Phase 2. This step covers the Odoo side.

## What Odoo 20 CE already covers (image `20.0-0.11.0`, checked 2026-12-16)
| Need | CE module | Note |
|---|---|---|
| Price per kg and per piece (kemeja, bed cover, sepatu) | `product` UoM kg / Units, `point_of_sale` `to_weight` (scale) | Reguler / express = two products or a product variant |
| Counter order, ticket, receipt | `point_of_sale` | |
| Order taken now, paid at pick-up | `sale_management` + `pos_sale` (cashier loads the sale order in POS, down payment or full payment) | CE POS "Customer Account" (`pay_later`) also exists, but CE has no settle-due screen in POS, so the sale-order route is used |
| Prepaid deposit / paket kiloan (e.g. pay 25 kg, get 30 kg) | `loyalty` + `pos_loyalty` + `sale_loyalty` program types `ewallet`, `loyalty`, `promotion`, `coupons` | Top-up in POS; balance spent in POS or on a sale order |
| Membership discount | `product.pricelist` per customer | |
| Pick-up / delivery time slots | `point_of_sale` `pos.preset` (`use_timing`, slots per interval) | Delivery fee = service product on the order |
| Consumables (detergent, softener, plastic, hangers) | `purchase`, `stock` (storable, AVCO), consumption by stock move | Not per order in release 1 (see gap 4) |
| Customer messages | `sms` / `pos_sms` (paid Odoo IAP credits) | WhatsApp is Enterprise |
| Tax: PPN for PKP, PPh Final 0.5 % for UMKM | `l10n_id`, `l10n_id_efaktur_coretax`; `athera_l10n_id_pph_final`; POS sales not invoiced → `athera_retail` recap | Release 1 (steps 1–7) |
| P&L / BS, bank import + reconcile, QRIS (statis) | release 1 (`athera_*`) | Done in steps 1–5 |

## Gaps
| # | Gap | Why it matters | Proposal | Size |
|---|---|---|---|---|
| 1 | Order status through the workshop | The laundry's daily question: "where is order X, what is due today?" CE sale orders have no production stages | `athera_laundry`: a laundry order linked to the sale order (ticket number, items/kg, promised date from the service level: reguler 3 days, express 1 day, kilat 6 hours, all per company), stages Diterima → Dicuci → Disetrika → Siap diambil → Diambil (+ Batal), kanban + list "jatuh tempo hari ini / terlambat" | M |
| 2 | Tags / labels | Every bag and item carries the ticket number | PDF label per order (ticket, customer, item count, promised date) for an 80 mm receipt printer | S |
| 3 | "Siap diambil" message | Customers expect a WhatsApp message | Button + stage hook opens a `wa.me` click-to-chat link with a prefilled Indonesian message (no API, no cost); SMS through CE `sms` optional | S |
| 4 | Unclaimed laundry + receivables | Clothes left for weeks, unpaid orders | Report: ready but not picked up > N days, with balance due; per-customer outstanding from the sale order / invoice | S |
| 5 | Consumable cost per kg | Owners price by cost per kg | Release 1: monthly consumable usage (stock moves to a "Pemakaian" location) ÷ kg processed, on screen + XLSX; no per-order BoM | S |
| 6 | Damage / lost item claims | Disputes | Not in release 1: note + photo on the laundry order (CE chatter) | — |
| 7 | Customer app / order tracking page | Nice to have | Not in Phase 1 (Next.js portal, T2) | — |

## Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| 9.1 | Run CE tests of `sale`, `sale_management`, `pos_sale`, `loyalty`, `sale_loyalty`, `pos_loyalty`, `pos_sms` on our image | Throwaway DB `test_svc` (+ `l10n_id`) on `20.0-0.11.0` → 0 failed / 0 errors |
| 9.2 | `athera_laundry`: laundry order on the sale order, stages, promised date per service level, kanban + due lists, label PDF, `wa.me` message, unclaimed report, consumable cost per kg (SPEC + REFERENCES in `docs/modules/athera_laundry/`) | `make test`: promised date per service level (incl. kilat across closing time), stage flow + no skip back after Diambil, label renders, wa.me link escapes text + normalises 08… → 628…, unclaimed list, cost per kg, multi-company isolation |
| 9.3 ✅ 2026-12-16 | Demo script `scripts/demo/laundry.py`, company "Laundry Demo Athera" (fictitious, non-PKP UMKM, PPh Final 0.5 %): buy detergent/plastic → drop-off in POS-loaded sale order (kiloan by weight + satuan), one prepaid paket kiloan, one express; stages through to Siap diambil; pick-up paid in POS (cash + QRIS statis); unclaimed order; month-end PPh Final, laba rugi + neraca | `CHECK ok` on a local throwaway DB → 38 `CHECK ok`: 4 tickets (reguler/express, kg + potong, 2 labels), deposit 200,000 − 35,000 = 165,000 (liability), pick-ups Tunai / QRIS (statis) / deposit, 1 unclaimed 49,000, bahan 42,450 / 12.5 kg = 3,396 per kg, PPh Final 662.50 on omzet 132,500, laba rugi net 89,387.50, stock = GL, neraca balanced |
| 9.4 ✅ 2026-12-16 | Release + run 9.3 on `demo_prod` | Tag deployed; `demo_prod` → all `CHECK ok`; earlier demos still ok → `v0.12.0` deployed, `laundry.py` 38 `CHECK ok` (company 6), reruns laundry 38 / logistics 28 / retail 34 / fnb 31 / release1 17 `CHECK ok` |

## Build defaults (owner "ok default" 2026-12-16)
1. Services vertical = laundry (default) — or another service business?
2. Drop-off is entered as a **sale order** and paid in POS at pick-up or in advance (default), not as a POS order paid on the spot only.
3. Demo company is **non-PKP** (PPh Final 0.5 %), the common laundry UMKM case; PKP laundries use the existing PPN + e-Faktur / digunggung recap.
4. Customer notification = `wa.me` click-to-chat (free, manual send); no WhatsApp API in release 1.

## Findings from the demo (step 9.3)
- Prepaid paket = CE eWallet (`loyalty` program type `ewallet`) sold in POS; the top-up product and the eWallet spend product book to a liability account *Deposit Pelanggan*, so a deposit is not turnover (PPh Final) until it pays for laundry. A bonus ("pay 25 kg, get 30 kg") is not modelled: it would leave the liability short; use a promotion instead.
- A POS top-up line needs `gift_card_vals = {"program_id": …}` (what the POS UI sends), else CE creates no card.
- Consumables are taken with an internal transfer from stock to the usage location; CE 20 books it (Dr expense, Cr inventory) only when that location has a *valuation account* (as the retail stock-count location).
- Pick-up: the cashier loads the sale order in POS (`pos_sale`); `amount_unpaid` drops to 0; staff then press *Diambil* (not automatic on payment in release 1).

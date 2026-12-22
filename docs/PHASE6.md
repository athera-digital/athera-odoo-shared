# Phase 6 — Roadmap verticals + corporate (plan)

Owner 2026-12-20 ("ok default"): Phase 6 = the brief's original Phase 5 (athera-infra DECISIONS F V2 + Phases row 5:
hospitality, rental, plantation verticals; corporate environment + pricelist), moved here on 2026-12-19.
Order: **H hospitality** first, then **R rental**, **P plantation**, **C corporate**. Choices marked *(default)* wait for the
owner's "ok default" or a change.

## Rules for this phase
- Same as Phase 5 (`docs/PHASE5.md`): T4 (no Enterprise code, only public descriptions in `REFERENCES.md`), `depends` =
  CE core + Athera modules, T10 per module, the **Development standard** (existing Odoo first, relations, buttons, views,
  filters, overview, Indonesian UI, market-ready) applies to every new module.
- Indonesian rules (PBJT, foreign-guest reporting, plantation tax) are checked against the regulation in force when the
  module is built, and listed in `REFERENCES.md`.
- A vertical is done when (F V3): Odoo modules + demo script on `demo_prod` + onboarding question bank + engine rules +
  Excel templates where the vertical needs other master data.

## Verticals

| Rank | Vertical | Scope *(default)* | Size |
|---|---|---|---|
| H | Hospitality | Small hotel, guest house, villa, homestay (UMKM up to ~60 rooms, one property per company): rooms, reservations, check-in/out, folio, housekeeping, night audit, PBJT perhotelan; hotel restaurant = existing FnB vertical | L |
| R | Rental | Vertical on top of `athera_rental` (B5): equipment / vehicle rental business; only gaps the B5 demo did not cover (contracts per month for vehicles, driver, fuel/km) + question bank | S–M |
| P | Plantation | Smallholder / estate (sawit, karet, kopi): blocks, harvest (FFB/TBS) per block and worker, piece-rate wages via `athera_payroll`, purchase from plasma farmers, mill delivery | L |
| C | Corporate | Not a module: dedicated environment per client (T7 separate server, `client-promote`), corporate pricelist (B4), SLA (Helpdesk), multi-company consolidation gaps | M |

R, P and C get their own audit + plan section (like H below) when they start.

## H — Hospitality

### What Odoo 20 CE + Athera already cover (image `20.0-0.17.0`)
| Need | Module | Note |
|---|---|---|
| Restaurant / room service / bar | `pos_restaurant` + `athera_fnb` (PBJT makanan/minuman, food cost) | FnB vertical (Phase 1) |
| Guest bill paid later, deposit, invoice to company (corporate guest, travel agent) | `sale_management`, `account` (down payment invoice) | Folio = sale order *(default, see H gaps)* |
| Room price per season / weekday, corporate rate | `product.pricelist` (date ranges, per customer) | Rate per night = product price |
| PBJT 10 % (pajak daerah) | `athera_fnb` PBJT tax + recap | PBJT jasa perhotelan uses the same tax type (UU 1/2022 HKPD, max 10 %) |
| PPN for PKP hotels, PPh Final for UMKM | `l10n_id`, e-Faktur, `athera_l10n_id_pph_final` | Release 1 |
| Staff, shifts, payroll incl. service-charge share | `hr`, `athera_payroll` (B6) | Service-charge distribution = payroll component *(default)* |
| Linen, amenities stock | `stock`, `purchase` | Consumption by internal transfer (as laundry) |
| Bank, QRIS, reconcile, P&L / BS | release 1 + Phase 5 Track A | |

### Gaps
| # | Gap | Proposal *(default)* | Size |
|---|---|---|---|
| 1 | Rooms and room types | `athera_hotel`: room type (product, capacity, base rate), room (number, floor, type, status) | S |
| 2 | Reservation and availability per night | Reservation (guest, room type / room, arrival–departure, adults/children, source: walk-in, phone, OTA, travel agent, corporate), availability calendar room × night, no double booking of a room, overbooking per room type only for managers; booking confirmation PDF + `wa.me` | M |
| 3 | Check-in / check-out | Check-in assigns the room, guest registration (KTP / passport, nationality, photo as attachment), deposit; check-out refused while the folio is unpaid (unless charged to a company) | M |
| 4 | Folio | Folio = CE `sale.order` per stay (no parallel billing model); room nights added by the night audit, extras (minibar, laundry, transport) as lines; POS restaurant order *charge to room* → folio line (glue `athera_hotel_pos`, auto-install); split folio to a company (travel agent / corporate) | M |
| 5 | Housekeeping | Room status Bersih / Kotor / Diperiksa / Rusak (out of order blocks availability), daily task list per housekeeper, status after check-out automatic | S |
| 6 | Night audit | Daily wizard: post room nights for in-house guests, mark no-shows (fee per policy), roll the hotel date; refused twice for the same date | S |
| 7 | Reports and overview | Arrivals / departures / in-house, occupancy %, ADR, RevPAR per day/month, revenue per source and room type (pivot + graph), mapped for an Insight page later | S |
| 8 | Foreign guest report | List of foreign guests (WNA) with passport data for the Imigrasi report (APOA, UU 6/2011 art. 72), XLSX export; no API | S |
| 9 | OTA / channel manager | Not in Phase 6: OTA bookings entered by hand with source + commission %; channel-manager API later | — |
| 10 | Online booking engine, key cards, door locks | Not in Phase 6 | — |

### Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| H.1 ✅ 2026-12-20 | SPEC + REFERENCES (`docs/modules/athera_hotel/`: public docs only, PBJT perhotelan + APOA checked) + CE tests of `sale`, `sale_management`, `pos_restaurant`, `pos_sale`, `resource` on our image | CE tests on `20.0-0.17.0` → 0 failed / 0 errors → DB `ce_hotel_p6` 0 failed, 0 error(s) of 497; SPEC defaults owner "ok default" |
| H.2 ✅ 2026-12-20 | `athera_hotel` (own app **Hotel**) + glue `athera_hotel_pos` (build notes in SPEC) | `make test` 0 failed: no double booking of a room, availability per night incl. out-of-order, night audit posts each night once, no-show fee, check-out refused on an unpaid folio, POS charge to room lands on the folio, PBJT on room nights, occupancy/ADR/RevPAR from a fixed set, multi-company isolation; clean uninstall; `id_ID` |
| H.3 ✅ 2026-12-21 | Demo script `scripts/demo/hotel.py`, company "Hotel Demo Athera" (fictitious, PKP? *(default: non-PKP UMKM, PPh Final 0.5 % + PBJT 10 %)*): 8 rooms in 2 types, walk-in + OTA + corporate reservations, check-in, restaurant charge to room, night audit 3 nights, one no-show, check-out paid (cash + QRIS statis) and one billed to a company, housekeeping, month-end PBJT recap, PPh Final, laba rugi + neraca | all `CHECK ok` locally, rerun ok |
| H.4 ✅ 2026-12-21 | Release + install on `demo_prod` (owner OK) | `hotel.py` `CHECK ok` on `demo_prod`; earlier 14 demos still ok |
| H.5 ✅ 2026-12-21 | Onboarding: question bank `hospitality` × 4 divisions + engine rules (→ `athera_hotel`, `pos_restaurant` + `athera_fnb` when there is a restaurant) + expected case | athera-onboarding `make test` 0 fail, `test-odoo` case ok |

### Build defaults (owner "ok default" 2026-12-20)
1. One property per company; chains = multi-company (existing).
2. Folio = CE sale order; no own invoice model.
3. PBJT perhotelan reuses the `athera_fnb` PBJT tax and recap (so `athera_hotel` depends on `athera_fnb`); one PBJT recap per company covers food/drink and rooms.
4. Demo company is non-PKP UMKM (PPh Final 0.5 % + PBJT 10 %).
5. OTA, booking engine and door locks out of Phase 6.

## R — Rental

Target: car / motorbike rental (*rental mobil / motor*, with or without driver) and equipment rental (event, camera,
construction tools) as a vertical. Equipment rental is already covered by `athera_rental` (B5, demo *Sewa Demo
Athera*); track R adds what vehicles need and the onboarding vertical.

### What Odoo 20 CE + Athera already cover (image `20.0-0.18.0`)
| Need | Module | Note |
|---|---|---|
| Rental order, price per hour / day / week / month, availability per serial, pick-up / return, deposit, late + damage fee | `athera_rental` (B5) | Vehicle = rental product tracked by serial (one serial per unit, e.g. plate number) |
| Vehicles: plate, model, odometer log, services, insurance / lease contracts with expiry reminders, costs | `fleet` (+ `fleet_maintenance`, `account_fleet` costs from vendor bills) | CE, in the image |
| Long contracts billed monthly (corporate car lease 12 months) | `athera_sale_recurring` (B4) | Recurring order per vehicle; availability must still block the car *(gap 3)* |
| Drivers as employees, salary / daily rate | `hr`, `athera_payroll` (B6) | Daily-paid driver = existing daily TER payroll |
| PPN (PKP), PPh Final 0.5 % (UMKM), PPh 23 2 % withheld by corporate customers | `l10n_id`, `athera_l10n_id_pph_final`, CE withholding | Release 1 + B5 note |
| Bank, QRIS, reconcile, reports | release 1 + Phase 5 Track A | |

### Gaps
| # | Gap | Proposal *(default)* | Size |
|---|---|---|---|
| 1 | Rental unit ↔ vehicle | Glue `athera_rental_fleet` (depends `athera_rental`, `fleet`; auto-install): serial ↔ `fleet.vehicle` (one-to-one, same company); vehicle form shows its rentals + utilisation; vehicle in service / with an expired STNK, KIR or insurance contract is not available (blocks like out-of-order) | S |
| 2 | Odometer, km and fuel | Pick-up / return wizard asks odometer + fuel level (1/8 steps) per vehicle → `fleet.vehicle.odometer` logs; product setting *km per day included* + *price per extra km*; *fuel fee per 1/8 short*; fees added as lines on return (waivable by a manager like late fees) | S |
| 3 | Monthly contracts for vehicles | Rental order *Kontrak bulanan*: period of N months on one order, invoiced monthly by `athera_sale_recurring` (glue `athera_rental_recurring`, auto-install) while the vehicle stays blocked for the whole contract; replacement car during service = swap serial on the order with a log line | M |
| 4 | With driver (*dengan sopir*) | Rental line option *Dengan sopir*: driver fee per day (service product), driver (`hr.employee` tagged *Sopir*) per order, no double-booking of a driver, driver overtime per hour beyond 12 h/day *(default)*; out-of-town allowance as a manual line | S |
| 5 | Traffic fines, tolls, parking after return | Manual *Biaya tambahan* lines on the order after return (tol, parkir, tilang ETLE) → extra invoice; no API | — |
| 6 | Onboarding | Question bank `rental` × 4 divisions (vehicles vs equipment, with driver, monthly contracts, deposit, PPh 23 customers) + engine rules → `athera_rental` + glues + `fleet` | S |
| 7 | GPS tracking, online booking, e-KTP verification | Not in Phase 6 | — |

### Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| R.1 ✅ 2026-12-21 | This plan + SPEC/REFERENCES `docs/modules/athera_rental_fleet/` (glue covers gaps 1, 2, 4) + `athera_rental_recurring` (gap 3) + CE tests of `fleet`, `fleet_maintenance`, `account_fleet`, `hr_fleet` on our image | CE tests on `20.0-0.18.0` → 0 failed / 0 errors → DB `ce_fleet_r1` 0 failed, 0 error(s) of 35; SPEC defaults owner "ok default" |
| R.2 ✅ 2026-12-21 | `athera_rental_fleet` + `athera_rental_recurring` (as built: SPECs §as built; renewal quotation of a contract only invoices and extends the original order) | `make test` 0 failed: serial ↔ vehicle unique per company, vehicle in service / expired document not available, odometer + fuel logged on pick-up / return, extra-km and fuel fees, driver not double-booked, driver fee + overtime, monthly contract blocks the car for N months and invoices monthly, serial swap keeps the contract, company isolation; clean uninstall; `id_ID` |
| R.3 ✅ 2026-12-21 | Demo `scripts/demo/rental_vehicle.py`, company "Rental Mobil Demo Athera" (fictitious, *(default: non-PKP UMKM, PPh Final 0.5 %)*): 4 cars + 2 motorbikes, daily lepas kunci with extra km + fuel short, with-driver trip, 12-month corporate contract (2 invoices issued), one car in service, late return, P&L + BS | all `CHECK ok` locally, rerun ok |
| R.4 ✅ 2026-12-21 | Release + install on `demo_prod` (owner OK) | `rental_vehicle.py` `CHECK ok` on `demo_prod`; earlier 15 demos still ok |
| R.5 ✅ 2026-12-22 | Onboarding: question bank `rental` × 4 divisions + engine rules + expected case (athera-onboarding PR #60, `v0.12.0` deployed) | athera-onboarding `make test` 82 pass 0 fail, `test-odoo CASE=rental` 4 `CHECK ok` (21 modules, 2 config values) |

### Build defaults (owner "ok default" 2026-12-21)
1. Vehicle = `athera_rental` product tracked by serial, linked one-to-one to a CE `fleet.vehicle` (no own vehicle model).
2. Two glues: `athera_rental_fleet` (vehicle, odometer, fuel, driver) and `athera_rental_recurring` (monthly contracts); both auto-install.
3. Fees for extra km, fuel and driver overtime are order lines on return; a manager may waive them.
4. Demo company is a new non-PKP UMKM "Rental Mobil Demo Athera"; *Sewa Demo Athera* (equipment) stays as is.
5. GPS, online booking and identity verification out of Phase 6.

## P — Plantation

Target: smallholder groups and small estates (*kebun sawit, karet, kopi*; one estate per company, up to a few thousand
ha): blocks, field work and harvest per block and worker, piece-rate wages, purchase of crop from plasma / smallholder
farmers over the weighbridge, delivery to the mill (PKS) or buyer. Mill processing (CPO) is not in scope.

### What Odoo 20 CE + Athera already cover (image `20.0-0.19.0`)
| Need | Module | Note |
|---|---|---|
| Harvested crop (TBS, lateks, kopi cherry) as stock per kg, sales to mill / buyer, invoices | `stock`, `sale_management`, `account` | Crop = storable product in kg |
| Fertiliser, pesticide, tools purchase and issue to the field | `purchase`, `stock` | Issue by internal transfer / scrap-like consumption to a block *(gap 4)* |
| Cost and revenue per block | CE analytic accounts + plans | One analytic account per block *(default)* |
| Workers, daily-paid BHL, monthly staff, PPh 21 TER | `hr`, `athera_payroll` (B6), `athera_l10n_id_payroll` | Piece-rate amount enters as a *Payslip Input* component *(gap 3)* |
| Budget per block / season | `athera_budget` | Yield and cost vs budget |
| Fixed assets, depreciation | `athera_asset` | Mature plantations (TM) as assets *(gap 7)* |
| PPN (PKP), PPh Final 0.5 % (UMKM), bank, QRIS, reports | release 1 + Phase 5 Track A | |

### Gaps
| # | Gap | Proposal *(default)* | Size |
|---|---|---|---|
| 1 | Estate structure | `athera_plantation` (own app **Perkebunan**): estate → afdeling → block (code, area ha, crop, planting year, tree count, status TBM / TM / replanting), one analytic account per block created automatically | S |
| 2 | Harvest per block and worker | Daily harvest sheet per mandor (*Buku Kerja Mandor*): lines worker × block × quantity (janjang and/or kg, average bunch weight per block for TBS); *Konfirmasi* posts a stock receipt of the crop into the estate location with the block analytic; one sheet per mandor per day | M |
| 3 | Piece-rate wages (*premi / borongan*) | Rate table per crop and work type: basis per day, rate per kg / janjang above basis, daily wage for basis met; monthly button *Kirim ke Payroll* sums per worker into a payslip input (glue `athera_plantation_payroll`, auto-install with `athera_payroll`); rerun replaces, never doubles | M |
| 4 | Field work (*perawatan*) | Work order per block: type (pemupukan, semprot, piringan, pruning, sensus), workers × HK, material issued from stock (dosage per tree / ha) → cost per block on the analytic account; piece-rate rules of gap 3 also apply | S |
| 5 | Purchase from plasma / smallholder farmers | Weighbridge ticket (*tiket timbang*): farmer, truck plate, gross, tare, net, sortasi deduction %, price per kg of the period (entered by hand, e.g. *harga TBS penetapan Disbun*); tickets → vendor bill per farmer per period; deduction of farmer advances (fertiliser on credit, loans) as bill lines; PPh 22 on purchases of plantation produce where the buyer is an appointed collector (rule checked at build) | M |
| 6 | Delivery to mill / buyer | Delivery ticket from the estate (own + bought crop): truck, driver, estate net; mill net + mill grading entered on return → customer invoice on mill net; shrink report estate vs mill weight per trip | S |
| 7 | Immature plantation (TBM) cost | Costs on a TBM block are capitalised (block analytic → *TBM in progress* account); button *Jadikan TM* creates an `athera_asset` with the accumulated cost and the chosen useful life (bearer plant, PSAK 16 *(checked at build)*) | S |
| 8 | Reports and overview | Production per block / afdeling / month, ton per ha, harvester productivity, cost per kg, plasma purchase recap per farmer, yield vs `athera_budget`; overview cards | S |
| 9 | Onboarding | Question bank `plantation` × 4 divisions (crop, own blocks vs buying from farmers, piece-rate, mill delivery, TBM) + engine rules → `athera_plantation` + glue + `athera_payroll` + `athera_asset` | S |
| 10 | GIS maps, drone, mobile offline harvest app, mill processing, RSPO / ISPO traceability | Not in Phase 6 | — |

### Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| P.1 ✅ 2026-12-22 | This plan + SPEC/REFERENCES `docs/modules/athera_plantation/` (public docs only; PPh 22 collector rule, PPN on agricultural produce, bearer-plant accounting checked against the regulation in force) + CE tests of `stock`, `purchase`, `sale`, `analytic`, `hr` on our image | CE tests on `20.0-0.19.0` → 0 failed / 0 errors → DB `ce_plant_p1` 0 failed, 0 error(s) of 1445; SPEC defaults owner "ok default" |
| P.2 ✅ 2026-12-22 | `athera_plantation` + glue `athera_plantation_payroll` (build notes in SPEC) | `make test` 0 failed: block analytic created, one harvest sheet per mandor per day, harvest posts crop stock with block analytic, piece-rate above basis, payroll input rerun does not double, weighbridge net and sortasi, plasma bill with advance deduction, mill net invoice + shrink, TBM → TM asset with accumulated cost, company isolation; clean uninstall; `id_ID` → `make test` DB `test` 0/22, `test_gl_tb` 0 failed / 0 errors of 356 (19 new); uninstall 0 xmlids / tables / columns; `id_ID` labels ok |
| P.3 ✅ 2026-12-22 | Demo `scripts/demo/plantation.py`, company "Kebun Sawit Demo Athera" (fictitious, *(default: non-PKP UMKM, PPh Final 0.5 %)*): 2 afdeling, 6 blocks (one TBM), 8 harvesters + 1 mandor, a month of harvest sheets, pemupukan with fertiliser issue, 5 plasma farmers over the weighbridge (one with a fertiliser advance), 3 mill deliveries, piece-rate to payroll, one block TBM → TM, P&L + BS | all `CHECK ok` locally, rerun ok → 31 `CHECK ok` on a throwaway DB, rerun 31 `CHECK ok` |
| P.4 ✅ 2026-12-22 | Release + install on `demo_prod` (owner OK) | `plantation.py` `CHECK ok` on `demo_prod`; earlier 16 demos still ok → `v0.20.0` deployed, `demo_prod` 31 `CHECK ok` (company 24), rerun 31; 16 earlier demos all `CHECK ok` |
| P.5 ✅ 2026-12-22 | Onboarding: question bank `plantation` × 4 divisions + engine rules + expected case (athera-onboarding PR #62, `v0.13.0` deployed) | athera-onboarding `make test` 82 pass 0 fail, `test-odoo CASE=plantation` 4 `CHECK ok` (22 modules, 1 config value) |

### Build defaults (owner "ok default" 2026-12-22)
1. One estate per company; groups of estates = multi-company (existing).
2. Block = own model with one CE analytic account each (no parallel cost ledger).
3. Harvest sheet posts real stock (crop in kg); janjang count kept for TBS with an average bunch weight per block.
4. Piece-rate goes to payroll as a payslip input via an auto-install glue, so `athera_plantation` works without payroll.
5. Plasma price per kg is entered per period by hand (no Disbun API).
6. Demo company is a new non-PKP UMKM "Kebun Sawit Demo Athera" (sawit); karet / kopi covered by crop settings, not a second demo.
7. GIS, drone, mobile offline app, CPO processing and RSPO / ISPO out of Phase 6.

## C — Corporate

Target: clients with 31+ users (infra DECISIONS F B3), often a group of companies. Corporate is not a vertical: it is a
way to run any vertical for a bigger client. F T7: corporate → separate server; F B4/B5: custom price from
Rp5,000,000/month, the client pays its full server; F SLA: 24 h for critical, first response 30 min, critical fix 4 h.

### What already exists (2026-12-22)
| Need | Where | Note |
|---|---|---|
| Own container + own DB role, image `FROM athera-odoo` + client addons | infra `make client-new MODE=dedicated`, `make client-promote` (tested with `demo3`, 2026-12-07) | Runs on the one platform VPS; sizing fixed: workers 1, cron 1, `db_maxconn` 8, `mem_limit` 1536m *(gap 1)* |
| Separate server | — | No second host in `athera-infra` inventory, no runbook *(gap 2)* |
| Client registry + subscription + invoices | Athera ERP `athera_subscription` (`athera.client.instance` mode shared / dedicated) | No segment, no corporate price list, no server-cost line *(gap 3)* |
| SLA per segment | `athera_helpdesk` (B2): SLA targets in working hours of a calendar, segment by partner tag | Not configured in Athera ERP with the F SLA table *(gap 4)* |
| Several companies in one DB, inter-company users | CE multi-company | Reports are per company: no group P&L / balance sheet, no inter-company elimination *(gap 5)* |
| Segment `corporate` in onboarding | athera-onboarding (DB check `umkm` / `mid` / `corporate`) | Engine does not change the recommendation for corporate *(gap 6)* |

### Gaps
| # | Gap | Proposal *(default)* | Size |
|---|---|---|---|
| 1 | Sizing profile | `athera-client` option `PROFILE=corporate` for dedicated clients: workers 4, cron 2, `db_maxconn` 24, `mem_limit` 4g, longer `limit_time_real` for reports; stored in `client.env`, kept by promote / resume | S |
| 2 | Corporate server | Runbook + ansible inventory group `corporate`: same `make apply` roles (hardening, Docker, Postgres, Traefik, backup, Kuma agent) on a client-paid VPS, then `make client-new … MODE=dedicated PROFILE=corporate HOST=<host>`; backups to the same restic repo with the client tag. **Tested on the current VPS only** (throwaway client `corp1`, profile corporate); a second server is bought when the first corporate client signs | M |
| 3 | Corporate price in Athera ERP | Field *Segmen* (UMKM / Menengah / Korporat) on `athera.client.instance`; CE pricelist *Korporat* (base from Rp5,000,000, F B4) selected on the subscription; license product *Server khusus* (price = server cost, F B5) | S |
| 4 | SLA in Athera ERP | Data in `athera_subscription` (or a small config script): partner tags UMKM / Menengah / Korporat, 3 calendars (Mon–Fri 09–17, Mon–Sat 08–18, 24 h), SLA policies per F SLA table (first response 4 h / 2 h / 30 min; critical reach *Solved* 2 days / 1 day / 4 h); tag set from the instance segment | S |
| 5 | Group reporting | New module `athera_consolidation` (app inside *Akuntansi* menu): consolidation group = parent + subsidiaries (same currency IDR, same CoA `l10n_id`, ownership 100 % *(default)*); consolidated trial balance, P&L and balance sheet = sum per account of the chosen companies and period; inter-company elimination = move lines whose partner is another company of the group on receivable / payable / revenue / expense, listed in a mismatch report; XLSX + PDF | M |
| 6 | Onboarding | Segment `corporate` (or 31+ users): engine adds `athera_consolidation` when the client has 2+ companies, marks hosting *dedicated, corporate profile* and SLA *Korporat*; no new question bank | S |
| 7 | Minority interest, foreign-currency translation, partial ownership, inter-company automatic mirroring of invoices, SSO / LDAP | Not in Phase 6 | — |

### Plan (one check per step)
| Step | Work | Check |
|---|---|---|
| C.1 | This plan + SPEC/REFERENCES `docs/modules/athera_consolidation/` (PSAK 110 laporan keuangan konsolidasian, public docs only) | SPEC defaults owner "ok default" |
| C.2 ✅ 2026-12-22 | `athera_consolidation` | `make test` 0 failed: sum of two companies per account, elimination of inter-company AR/AP and revenue/expense, mismatch listed, user sees only groups whose companies are all allowed to them, clean uninstall → `make test` DB `test` 0/22, `test_gl_tb` 0 failed / 0 errors of 367 (13 new); uninstall 0 xmlids / tables / models; `id_ID` labels ok |
| C.3 ✅ 2026-12-22 | Demo `scripts/demo/corporate_group.py`: fictitious PKP group "Grup Demo Athera" (holding + trading + services subsidiary), inter-company sale + management fee, consolidated P&L + BS | all `CHECK ok` locally, rerun ok → 27 `CHECK ok` on a throwaway DB, rerun 27 |
| C.4 ✅ 2026-12-22 | Release + install on `demo_prod` (owner OK) | `corporate_group.py` `CHECK ok` on `demo_prod`; earlier 17 demos still ok → `v0.21.0` deployed, `demo_prod` 27 `CHECK ok` (group id 1), rerun 27; 17 earlier demos all `CHECK ok` |
| C.5 | Athera ERP (athera-erp): segment field, pricelist *Korporat*, product *Server khusus*, SLA tags / calendars / policies | athera-erp `make test` 0 failed; on ERP a test ticket of a corporate client gets the 30-min target |
| C.6 ✅ 2026-12-22 | athera-infra: `PROFILE=corporate`, runbook *Corporate server*, inventory group; throwaway `corp1` created, promoted, checked, removed (owner OK, touches production VPS) | athera-infra #186 + client-template #3 (base pin 0.1.0 → 0.21.0, root had no GHCR login); `corp1` mem 4g, workers 4, cron 2, `db_maxconn` 24, 8 Odoo processes, healthy, `/web/login` 200; after `client-remove` no DB / role / router / container / image / allowlist / DNS, repo archived |
| C.7 ✅ 2026-12-22 | athera-onboarding: corporate rules + expected case | onboarding #64: segment condition, `hosting` (corporate → dedicated, profile corporate, SLA Korporat), `fin.group_companies` + `fin.consolidation`; `make test` 86 pass 0 fail, `test-odoo CASE=corporate` 4 `CHECK ok`, kedai 7 ok; `v0.14.0` deployed (run 50976015103) |

### Build defaults (owner "ok default" 2026-12-22)
1. Corporate test runs on the current VPS (throwaway `corp1`); no second server until a corporate client pays for it.
2. Consolidation only for 100 %-owned subsidiaries in IDR on the same CoA; elimination by partner = group company.
3. Corporate price = CE pricelist in Athera ERP; the quote amount stays a manual decision (custom from Rp5,000,000).
4. SLA = `athera_helpdesk` policies by partner tag in Athera ERP, numbers from F SLA.
5. Demo group is PKP (corporate clients are PKP), one DB with 3 companies on `demo_prod`.

## Exit criterion *(default)*
H, R and P each done per F V3 (modules + demo on `demo_prod` + question bank + engine rules); C documented and tested once
with a throwaway corporate environment. Brief exit "second client live in a different vertical" is tracked on the Board,
not a build step.

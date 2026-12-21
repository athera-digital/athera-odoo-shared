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

## Exit criterion *(default)*
H, R and P each done per F V3 (modules + demo on `demo_prod` + question bank + engine rules); C documented and tested once
with a throwaway corporate environment. Brief exit "second client live in a different vertical" is tracked on the Board,
not a build step.

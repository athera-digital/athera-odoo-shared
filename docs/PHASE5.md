# Phase 5 — roadmap verticals + corporate (plan)

Product brief: athera-infra `docs/DECISIONS.md` section F, row "5 Roadmap verticals + corporate":
hospitality, rental, plantation (V2) and a corporate environment + pricelist (B2, B4, T7).
Exit criterion: **a second client live in a different vertical**.
Written 2026-12-19. Choices marked *(default)* wait for the owner's "ok default" or a change.

## Where Phase 4 stands

Phase 4's exit ("first client live within 1 month, BAST signed") is **not met**: there is no real client yet
(DECISIONS F Phase 4 choices: dashboards were built on tenant `demo`). Phase 5 therefore follows the Phase 1
pattern: each vertical becomes sellable on `demo_prod` (V3 minus "≥1 pilot client live"), and the
exit criterion of both phases is met when real clients sign.

## Audit — Odoo 20 CE in image `athera-odoo:20.0-0.13.0` (checked 2026-12-19)

| Vertical | CE has | CE lacks (Enterprise or absent) |
|---|---|---|
| Hospitality | `pos_restaurant`, `pos_self_order`, `resource`, `calendar`, `event`, `maintenance`, `hr_attendance` | No hotel module: rooms, reservations, folio, check-in/out, room charge from POS, housekeeping |
| Rental | `sale`, `stock` (lots/serials), `repair`, `maintenance`, `fleet` | `sale_renting` is Enterprise: rental periods, pick-up/return, late fees, availability per serial |
| Plantation | `stock`, `purchase`, `mrp`, `analytic`, `project`, `hr_timesheet`, `fleet`, `maintenance` | Nothing for estates: blocks/afdeling, harvest per block, piece-rate (premi) pay, weighbridge, cost per hectare |
| Corporate | `client-promote` (dedicated container), `athera_subscription` | Separate-server provisioning, corporate pricelist |

All three verticals are built from scratch (T4: OCA/Cybrosys/Apps Store = feature reference only).

## Choices *(default)*

| No | Choice | Default | Reason |
|---|---|---|---|
| C1 | Order | **Rental → hospitality → plantation → corporate** | Smallest first (rental reuses `sale` + serials like laundry/retail); plantation is the largest and needs payroll-like premi |
| C2 | Hospitality scope | Small hotel / guesthouse / villa (UMKM–mid): rooms, reservations, folio, check-in/out, POS charge to room, housekeeping status. **No OTA channel manager** (Traveloka/Booking) | Channel managers are paid third-party APIs; reservations are entered by front office |
| C3 | Rental scope | Equipment rental (alat berat ringan, peralatan event, kamera): rental order with period, availability per serial, pick-up/return, deposit, late fee, damage via `repair` | Covers the common UMKM rental shapes without vehicle-specific features |
| C4 | Plantation crop | **Kelapa sawit** (TBS): estate → afdeling → blok, harvest per block (janjang, kg), premi per harvester, weighbridge ticket, TBS sale, cost per hectare | Most common estate crop; other crops later as configuration |
| C5 | Premi pay | Plantation computes premi amounts and exports them (XLSX); **no payroll** | Payroll (PPh 21 TER, BPJS) is Release 2 (DECISIONS F localisation) |
| C6 | Corporate environment | Ansible role + `athera-corporate` script that builds a dedicated Odoo stack on a fresh Ubuntu server, tested on a **throwaway local container/VM**; a real server only when a corporate client signs (owner buys it) | No cost before a sale; same layout as this VPS |
| C7 | Corporate pricelist | In Athera ERP: product "Corporate" from Rp5,000,000/month + infrastructure fee as a separate line (B4); quote template | B4 already fixes the base |
| C8 | Per vertical, also: onboarding questions (4 divisions) + engine rules (athera-onboarding), and an Insight page (athera-insight) | Same as Phases 2–4 | V3: a vertical is sellable only with questions + templates + module |

Tax rules for each vertical (e.g. PBJT on hotel services, PPN on rental, PPN on TBS sales) are checked against the
DJP / local-regulation texts in force **when the module is built**, never from memory (DECISIONS F).

## Plan (one check per step)

Each vertical repeats the Phase 1 rhythm: plan + CE tests → module → demo script → deploy on `demo_prod` →
onboarding questions + rules → Insight page.

| Step | Work | Check |
|---|---|---|
| 10.1 | Rental plan `docs/RENTAL.md` (SPEC, REFERENCES) + CE `sale`/`stock`/`repair` tests on our image | CE tests 0 failed |
| 10.2 | `athera_rental`: rental order lines with period, serial availability (no double booking), pick-up/return pickings, deposit, late fee, damage → repair order | `make test` 0 failed (new tests: overlap refused, late fee amount, deposit refund) |
| 10.3 | `scripts/demo/rental.py` (company "Sewa Demo Athera") | all `CHECK ok` locally |
| 10.4 | Release, deploy, install on `demo_prod` | `rental.py` all `CHECK ok` on `demo_prod`; earlier demo scripts still ok |
| 10.5 | Onboarding: `rental` questions × 4 divisions + engine rules + expected cases | athera-onboarding `make test` 0 fail |
| 10.6 | Insight page `/rental` (utilisation per item, on rent, late returns, revenue) | mart = Odoo on throwaway Odoo with `rental.py` |
| 11.1–11.6 | Hospitality, same rhythm: `docs/HOSPITALITY.md`, `athera_hotel` (rooms, reservations, folio, check-in/out, POS room charge, housekeeping), `hotel.py` ("Penginapan Demo Athera"), deploy, onboarding, Insight `/hotel` (occupancy, ADR, RevPAR) | as 10.x; extra test: POS order charged to room → on folio, paid once at check-out |
| 12.1–12.6 | Plantation, same rhythm: `docs/PLANTATION.md`, `athera_plantation` (estate/afdeling/blok, harvest, premi XLSX, weighbridge, TBS sale, cost per ha via analytic), `plantation.py` ("Kebun Demo Athera"), deploy, onboarding, Insight `/plantation` (yield per ha, harvest per block, cost per ha) | as 10.x; extra test: premi = rate × janjang over target, cost per ha = analytic total / area |
| 13.1 | Corporate pricelist in Athera ERP (product, quote template) | athera-erp `make test`; quote shows base + infra fee lines |
| 13.2 | Corporate environment: Ansible role + `athera-corporate` | throwaway local VM/container: Odoo login 200 over HTTPS, backup + restore ok, then destroyed |
| 13.3 | Phase 5 docs + Board | Board row updated; exit criterion waits for a second real client |

## Not in Phase 5
- OTA channel managers, hotel door locks, payment gateways beyond CE QRIS.
- Payroll (Release 2), e-Bupot (Release 2).
- Real corporate server purchase (only when a corporate client signs).

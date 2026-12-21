# athera_rental_fleet — references (T4: feature reference only; Enterprise code never read)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-21 | Odoo 20 CE `fleet` (`fleet.vehicle`, `fleet.vehicle.odometer`, `fleet.vehicle.log.contract`, `fleet.vehicle.log.services`), `fleet_maintenance`, `account_fleet`, `hr_fleet` on image `20.0-0.18.0` | Vehicle master, odometer log, contracts with expiry, services; reused as is |
| 2026-12-21 | CE tests DB `ce_fleet_r1`, `-i l10n_id,fleet,fleet_maintenance,account_fleet,hr_fleet --test-tags /fleet,/fleet_maintenance,/account_fleet,/hr_fleet` on the local image (same digest-pinned Odoo base as `20.0-0.18.0`) → 0 failed, 0 error(s) of 35 tests | R.1 check |
| 2026-12-21 | Common Indonesian car-rental practice (*lepas kunci* / *dengan sopir*, 12-hour driver packages, fuel returned at the same level, km limits) | Defaults only; **all fee rules, names and the availability blocking are Athera's own** |
| to recheck at R.2 | UU 22/2009 LLAJ (vehicle registration STNK, periodic test KIR for commercial vehicles, driving time limits art. 90), PP 55/2012 | STNK / KIR as contracts with expiry; driver duty hours as a company setting (no legal enforcement in software) |
| to recheck at R.2 | PPh 23 2 % on rental of assets and services (PMK 141/2015), PPh Final 0.5 % UMKM (PP 55/2022) | Noted only, as `athera_rental` §7 and `athera_l10n_id_pph_final` |

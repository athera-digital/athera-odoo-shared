# athera_3pl — REFERENCES

| Source | Used for |
|---|---|
| Odoo 20 CE `stock` (`stock.quant.owner_id`, `stock.move.line.owner_id`, `stock.package.parent_package_id`) | Customer stock = quants with the customer as owner; pallets = outermost packages |
| Odoo 20 CE `stock_account` `_should_exclude_for_valuation` | Owned quants stay out of the 3PL's valuation (no balance-sheet effect) |
| Odoo 20 CE `product.template._get_volume_uom_id_from_ir_config_parameter` | Product volume is m³ unless `product.volume_in_cubic_feet` = 1 (then converted) |
| `docs/LOGISTICS.md` (open questions, defaults) | End-of-day stock; receipt day counts, shipment day does not; rates in IDR excl. tax; one contract per customer per warehouse, new contract per rate change |
| Industry practice (3PL rate cards: storage per pallet/day, m³/day or location/month; handling in/out per order, line, unit or pallet; monthly minimum) | Billing bases. No regulation applies to the rates themselves |
| PMK 11 Tahun 2025 (JDIH Kemenkeu PDF `2025pmkeuangan11.pdf`, read 2026-12-16), Pasal 17 amending PMK 71/PMK.03/2022 Pasal 3 huruf c | Freight forwarding: 10 % × 11/12 × PPN rate (UU PPN Pasal 7 ayat (1) huruf b, 12 %) × *jumlah yang ditagih atau seharusnya ditagih* = 1.1 % |
| PMK 53 Tahun 2025 (JDIH PDF `2025pmkeuangan053.pdf`, read 2026-12-16) | Amends only PMK 11/2025 Pasal 20 (Coretax rules of PMK 81/2024); Pasal 17 unchanged |
| Odoo 20 CE `l10n_id_efaktur_coretax` (`_l10n_id_coretax_build_invoice_line_vals`, `_validate_tax_groups`, template `efaktur_coretax_invoice_line`) | XML fields and rounding (`OtherTaxBase` rounded first, VAT from it); code 05 already in CE's code list and allowed codes |
| Kring Pajak reply on X (search snippet only, page not readable) and practitioner guide bisapajak.id | Code 05: fill real transaction data, PPN field = besaran-tertentu amount. Field-level XML values for code 05 not published → Coretax draft import still to do (SPEC) |

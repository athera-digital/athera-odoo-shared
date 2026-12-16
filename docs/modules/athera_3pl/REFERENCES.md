# athera_3pl — REFERENCES

| Source | Used for |
|---|---|
| Odoo 20 CE `stock` (`stock.quant.owner_id`, `stock.move.line.owner_id`, `stock.package.parent_package_id`) | Customer stock = quants with the customer as owner; pallets = outermost packages |
| Odoo 20 CE `stock_account` `_should_exclude_for_valuation` | Owned quants stay out of the 3PL's valuation (no balance-sheet effect) |
| Odoo 20 CE `product.template._get_volume_uom_id_from_ir_config_parameter` | Product volume is m³ unless `product.volume_in_cubic_feet` = 1 (then converted) |
| `docs/LOGISTICS.md` (open questions, defaults) | End-of-day stock; receipt day counts, shipment day does not; rates in IDR excl. tax; one contract per customer per warehouse, new contract per rate change |
| Industry practice (3PL rate cards: storage per pallet/day, m³/day or location/month; handling in/out per order, line, unit or pallet; monthly minimum) | Billing bases. No regulation applies to the rates themselves; PPN rules are step 8.3 |

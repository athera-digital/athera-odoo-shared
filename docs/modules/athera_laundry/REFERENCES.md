# athera_laundry — REFERENCES

| Source | Used for |
|---|---|
| `docs/SERVICES.md` (audit of image `20.0-0.11.0`, gaps 1–5, build defaults) | Scope: ticket + stages, label, wa.me, unclaimed, cost per kg |
| Odoo 20 CE `sale` `sale.order.amount_unpaid`, `pos_sale` `_compute_amount_unpaid` | Balance due includes POS payments on the loaded sale order |
| Odoo 20 CE `uom` (`_has_common_reference`, `_compute_quantity`) | Weight lines → kg |
| Odoo 20 CE `stock_account` `stock.move.value`, `stock` `quantity_product_uom` | Consumable cost and quantity per move |
| WhatsApp Help Center "How to use click to chat" (`https://wa.me/<number>?text=<urlencoded>`, number in international format without `+`, `0` or dashes) | Click-to-chat link; no API, no cost (format from memory, not re-read at build time; checked again in the 9.3 demo) |
| Industry practice (Indonesian laundry kiloan: reguler 2–3 hari, express 1 hari, kilat 3–6 jam; laundry label per bag) | Default levels and label content |

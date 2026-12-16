# athera_laundry — SPEC

Laundry additions to Odoo 20 CE for the services vertical (Phase 1 step 9, `docs/SERVICES.md`). Sources: `REFERENCES.md`; decisions: `docs/DECISIONS.md` 2026-12-16.

## Drop-off = sale order
- Sale order field *Layanan laundry* (service level). When an order with a level is confirmed, one laundry order (ticket) is created; the smart button *Laundry* opens it (and creates it for a confirmed order without one).
- Payment stays CE: the cashier loads the sale order in POS (`pos_sale`) and takes a down payment or the full amount; *Sisa tagihan* on the ticket = the sale order's `amount_unpaid` (includes POS payments).
- Products flagged *Cucian (hitung kg/potong)* count towards the ticket: lines in a weight unit → kg (grams converted), other units → pieces. Other lines (delivery fee) do not count.

## Laundry order (`athera.laundry.order`)
- Ticket `LDR/<yy>/00001` (one sequence), customer + phone (from the sale order partner), service level, received, promised (computed, editable), ready / picked-up times, kg, pieces, number of bags (labels), note, chatter.
- Stages: Diterima → Dicuci → Disetrika → Siap diambil → Diambil, + Batal. Buttons move forward; going back is allowed before pick-up (rewash) and clears *Siap sejak*. *Diambil* only from *Siap diambil*. *Diambil* and *Batal* are final. Only cancelled tickets can be deleted.
- Views: kanban by stage (default), list (late in red, ready in green), filters *Sedang diproses*, *Jatuh tempo hari ini*, *Terlambat*, *Siap diambil*, *Belum lunas*; menu Sales → Laundry.
- Access: Sales users and POS users create/edit, Sales managers delete; Inventory users read. Company rule.

## Service levels (`athera.laundry.service.level`)
- Name, duration, unit *Hari* or *Jam kerja*, optional company (empty = shared). Defaults: Reguler 3 hari, Express 1 hari, Kilat 6 jam. Sales managers edit.
- Promised time, in the user's time zone (default Asia/Jakarta), shop open every day between the company's *Jam buka* / *Jam tutup* (default 07:00–21:00):
  - days: closing time on drop-off day + N (a drop-off after closing counts from the next day);
  - hours: counted inside opening hours only (before opening → starts at opening; what does not fit today continues at tomorrow's opening).
- No public holidays in release 1 (staff edit the promised time).

## Label
PDF *Label laundry* (80 × 60 mm, receipt/label printer): ticket, customer, phone, level, kg/pieces, promised time, *Kantong i/n* — one page per bag.

## WhatsApp (click-to-chat, no API)
*Siap diambil* opens `https://wa.me/<phone>?text=<message>` in a new tab when the customer has a valid phone; button *Kirim WhatsApp* while ready. Phone: digits only, `0…` / `8…` → `62…`, 10–15 digits else refused. Message (Indonesian): greeting, ticket, shop, balance due when > 0; fully URL-encoded.

## Unclaimed
`athera.laundry.order.unclaimed(company_id=None)` (JSON-2 too) and menu *Belum diambil*: tickets ready longer than the company's *Belum diambil setelah (hari)* (default 14), oldest first, with days waiting and balance due.

## Consumable cost per kg
- Company setting *Lokasi pemakaian bahan* (an inventory-loss location, e.g. "Pemakaian Laundry"). Staff move detergent, softener, plastic to it when used (CE internal transfer or scrap-style move).
- `athera.laundry.report.consumable_cost(date_from, date_to, company_id=None)` (JSON-2 too), wizard *Biaya bahan per kg* (screen + XLSX), Inventory users: per product, done moves into the usage location minus moves back, valued at the move's stock value; ÷ kg of tickets received in the period (not cancelled). No per-order recipe (release 1).

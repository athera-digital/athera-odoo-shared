# athera_sale_recurring — SPEC

Phase 5 step B4 (`docs/PHASE5.md`, track B). Own app **Langganan** *(default)*: recurring sales on the CE sales order, for
the client's own customers (rent of a service, maintenance contract, membership, SaaS, monthly laundry package). Enterprise
has this in `sale_subscription`; CE 20 has only invoice-level repetition (`account.move.auto_post` monthly / quarterly /
yearly), with no plan, no customer contract, no renewal and no MRR. Defaults marked *(default)* accepted by the owner
2026-12-20 ("ok default").

## 1. Existing Odoo first (CE 20, image `20.0-0.15.0`)
| CE already has | Used as |
|---|---|
| `sale.order` + `sale.order.line` (quotation → confirm, portal sign / pay, `_get_invoiceable_lines`, `_create_invoices`, `_prepare_invoice_line`, `qty_invoiced`) | The subscription **is** a confirmed sales order with a plan; invoices are made by CE `_create_invoices`, no parallel contract model |
| `sale_management` (`sale.order.template` + lines, optional products) | Template per plan: default plan, lines and end rule on a quotation template |
| `product.template` (`type` service / consu, `invoice_policy`), pricelists (`product.pricelist.item`) | Recurring flag on the product; price per period through own price lines per plan (below), pricelist still applies for discounts |
| `account.move` (`invoice_date`, `invoice_date_due`, payment terms, `action_post`, `action_send_and_print` / `account.move.send`), payments, `payment_state` | Period invoices, draft or posted per plan; unpaid status for the auto-close rule |
| `account.move.auto_post` (monthly / quarterly / yearly copy of one invoice) | Not used: it copies one invoice without a contract; left as is for one-off repeats |
| `mail` (chatter, activities, templates), `portal` (`/my/orders`) | Log of every period, renewal and close; customer sees the subscription in the portal |
| `athera_account_deferred` (Athera, optional) | Invoice lines get the period start / end dates when it is installed and its accounts are set (soft check, no dependency) |

New models and reason: `athera.recurring.plan` (period + rules; CE has nothing alike), `athera.recurring.price` (price per
product per plan), `athera.recurring.close.reason`, `athera.recurring.log` (one row per MRR change: start, upsell, downsell,
renewal, pause, close, for the MRR reports; a SQL view alone cannot rebuild history once lines change). Fields on
`sale.order` and `sale.order.line`, a flag on `product.template`.

## 2. Users and access
Groups *(default)*: *Langganan / User* (implies *Sales / User: Own Documents Only*, sees own subscriptions) and *Langganan /
Manager* (implies *Sales / Administrator*, all subscriptions, plans, close reasons, reports). Record rules = CE sale rules
(company, salesperson). Portal: customer sees own subscriptions (CE `/my/orders` + period fields), can close when the plan
allows it.

## 3. Features
### 3a. Plans (`athera.recurring.plan`)
Name, period (*N* × week / month / year), invoice timing *Di muka (prepaid)* / *Di akhir periode (postpaid)* *(default:
prepaid)*, invoice mode *Draft* / *Post* / *Post + kirim e-mail* *(default: post + send)*, minimum term (number of periods),
auto-close after *N* days unpaid (0 = off) *(default: 0)*, renewal: *Otomatis* (term repeats) / *Manual* (renewal quotation
*N* days before end) *(default: automatic)*, customer may close in the portal (yes / no), invoice e-mail template, company,
quotation template. Smart buttons: subscriptions, products.

### 3b. Recurring products and prices
`product.template` flag *Produk berulang* (service or goods; goods need invoice policy *Ordered*). Tab *Harga berulang*:
price per plan (e.g. monthly 150,000, yearly 1,500,000); without a line the CE price (pricelist included) is used per period.
A plan price replaces the pricelist price; line discounts still apply.

### 3c. Subscription on the sales order
- A quotation with a plan becomes a subscription on confirm: fields *start date*, *next invoice date*, *end date* (end of
  the minimum term or empty = open-ended), *state* `draft` / `in_progress` / `paused` / `closed` (*Churned*), *MRR*
  (recurring lines converted to a month: week × 52/12, year ÷ 12).
- Recurring lines are invoiced once per period: each period's invoice carries `product_uom_qty` again with a line label
  `<product> — <period start> s.d. <period end>`; one-off lines (setup fee, goods) are invoiced once, on the first invoice.
- Prepaid: the first invoice covers the first period at confirm; postpaid: the invoice for a period is made on its last day.
- Cron daily *(default: 06:00 Asia/Jakarta)*: for every subscription in progress with *next invoice date* ≤ today, make the
  period invoice(s) (catch up missed periods), move *next invoice date* one period on, apply the invoice mode, log in
  chatter. A manual *Buat tagihan periode ini* button does the same for one subscription; no double invoice per period
  (period start stored on the invoice line).
- *Pause* (no invoices while paused; MRR unchanged, logged) / *Resume* (periods restart on the resume date when the next
  period has already begun, so paused periods are never invoiced); *Close* wizard (date: today or end of the
  current period; reason from the list; note) → state closed, no more invoices, logged. Closing before the minimum term is
  allowed for managers only.
- Auto-close: unpaid due invoices older than the plan's *N* days → closed with reason *Tidak bayar* (cron, logged).
- Renewal at *end date*: automatic → end date moves one term on (logged); manual → renewal quotation (copy with the same
  plan and lines, `athera_recurring_origin_id`) *N* days before end *(default N = 14)*; when the renewal is confirmed the
  old subscription closes on its end date with reason *Diperpanjang* and the new one starts the next day; without a
  confirmed renewal it closes on its end date with reason *Kontrak berakhir*.
- Upsell / downsell: button *Ubah langganan* → quotation linked to the subscription with its recurring lines; on confirm the
  lines are added / changed on the subscription; added quantities are prorated by days for the rest of the current period
  on a one-off invoice (prepaid only) *(default)*; removed quantities count from the next period (no credit note); MRR
  change logged.
- Reminder before each period invoice *(default: off)*; overdue follow-up stays with `athera_account_followup` when
  installed.

### 3d. Close reasons (`athera.recurring.close.reason`)
Configurable list; data: *Terlalu mahal*, *Tidak dipakai lagi*, *Pindah ke pesaing*, *Tidak bayar*, *Diperpanjang*,
*Kontrak berakhir*, *Lainnya*. Portal close picks from the list (no free text).

### 3e. Reports
- *Analisis langganan* (pivot / graph / list over subscriptions: count, MRR, ARR = MRR × 12; by plan, salesperson,
  customer, product, state, start month).
- *MRR* from `athera.recurring.log`: per month new / expansion / contraction / churn / net MRR, closing MRR; pivot and
  stacked graph.
- *Churn & retensi*: churned MRR ÷ opening MRR per month; cohort by start month (active count per month after start).
- Filters: *Berjalan*, *Dijeda*, *Berhenti*, *Akan diperpanjang* (end date in the next 30 days), *Tagihan belum dibayar*.

## 4. Relations and buttons
Subscription (sales order) → invoices (CE smart button), renewal and upsell orders (smart button *Perubahan*), log; plan →
subscriptions; customer form → smart button *Langganan* (count, MRR); invoice → its subscription and period. `depends`:
`sale_management`, `account` (CE only). Glues later: `athera_sale_recurring_stock` (recurring goods deliveries per period),
payment-token auto charge.

## 5. Views, search and filter
- `sale.order`: list *Langganan* (customer, plan, start, next invoice, end, MRR, state; optional columns salesperson,
  company), kanban by state, form tab *Langganan* (plan, dates, state, close reason, MRR, log), search with the filters of
  3e and group-bys plan / state / salesperson / start month; header buttons *Jeda*, *Lanjutkan*, *Tutup*, *Perpanjang*,
  *Ubah langganan*, *Buat tagihan periode ini*.
- Plans, prices, close reasons: list + form + search.
- Menus: *Langganan → Langganan* (all / quotations), *Pelanggan*, *Laporan* (Analisis, MRR, Churn & retensi),
  *Konfigurasi* (Paket berulang, Produk berulang, Alasan berhenti). No settings block: every option lives on the plan.

## 6. Dashboard
App home = subscription kanban with header figures. `overview_figures()` per company for Insight: active subscriptions,
MRR, ARR, new MRR and churned MRR this month, churn rate last month, subscriptions with unpaid invoices, renewals in the next
30 days.

## 7. Indonesian / market-ready
Amounts in company currency (IDR, no decimals on figures); PPN from the product taxes (CE), so each period invoice is a
normal faktur for e-Faktur / Coretax; dates in labels as `dd/mm/yyyy`. English source strings + `i18n/id.po`; manifest
complete, `static/description/` (icon, `index.html`, screenshots), `GUIDE.md`; clean uninstall (fields on CE tables dropped,
cron removed).

## 8. Out of scope
Automatic card / e-wallet charge with stored payment tokens (later glue with the gateway the owner picks), eCommerce
subscription checkout, recurring deliveries of goods (later glue), loyalty, commission, usage-based (metered) billing,
multi-currency per plan, plan switching by the customer in the portal.

## Checks (`make test`)
Plan period math (weekly / monthly / yearly, month end 31 → 28/29/30); confirm quotation with plan → in progress, dates set,
MRR (monthly 150,000 + yearly 1,200,000 → 250,000); prepaid first invoice covers period 1, one-off line only on the first
invoice; cron at next invoice date → one invoice for the period with the period label, next date moved; cron twice same day
→ no double invoice; missed periods caught up; postpaid invoice on the last day; invoice mode draft / post / post + send;
pause → no invoice, resume; close now / end of period, reason logged, no invoice after; user cannot close inside the minimum
term, manager can; auto-close after N days unpaid; automatic renewal moves end date; manual renewal quotation N days before
end, confirm → old closed *Diperpanjang*, new starts next day; upsell mid-period → lines added, prorated one-off invoice,
MRR log expansion; downsell → contraction; MRR report per month = sum of log; churn rate; price per plan beats the CE price,
line discount applies; portal: customer sees own subscription only, closes when allowed, refused when not; PPN on the
period invoice from the product taxes; company isolation; view helper (list / form / kanban / pivot / graph / search load,
menus open as Langganan User), overview figures; clean uninstall.

# athera_approvals — SPEC

Phase 5 step B1 (`docs/PHASE5.md`, track B). Own app **Persetujuan** (Approvals): approval requests of any kind (purchase
request, business trip, cash advance, contract, …) with approvers per type, minimum approvals, required approvers and
**levels by amount**, plus approval gates on purchase orders and outgoing payments through small glue modules. Enterprise
has this in `approvals` (+ `approvals_purchase`); CE 20 only has the PO two-step validation (one amount, one manager group).
Defaults accepted by the owner 2026-12-19 ("ok default").

## 1. Existing Odoo first (CE 20, image `20.0-0.14.0`)
| CE already has | Used as |
|---|---|
| `mail.thread` + `mail.activity.mixin`, activity type *To Do* | Request chatter; one activity per approver whose turn it is; done/cancelled when they decide |
| `purchase.order` state `to approve`, `button_confirm` → `_approval_allowed()` → `button_approve()`; company `po_double_validation` / `_amount` | PO gate (glue): `_approval_allowed()` also returns False while a PO approval rule applies and its request is not approved; approval of the request calls `button_approve()`. CE two-step setting keeps working when no rule applies |
| `account.payment` `draft` → `action_post()` → `paid` | Payment gate (glue): `action_post()` refused while a payment rule applies and its request is not approved |
| `hr.employee.parent_id` + `user_id` | Option *Atasan karyawan* (glue with `hr`): the requester's manager becomes a required first-level approver |
| `ir.sequence` | Request reference per type (`PR/2026/0001`) |
| `res.partner`, `product.product`, `uom` | Optional request fields Contact, Product lines |

New models and reason (CE has no generic approval model): `athera.approval.category` (type + rules), `athera.approval.category.approver`
(default approvers with level and amount threshold), `athera.approval.request` (request + workflow), `athera.approval.approver`
(one decision per approver per request), `athera.approval.product.line` (requested products), `athera.approval.overview` (dashboard).
New fields on CE: `purchase.order.athera_approval_request_id` and `account.payment.athera_approval_request_id` (glues only).

## 2. Users and access
| Group | Implies | Can |
|---|---|---|
| *Persetujuan / Pengguna* `athera_approvals.group_user` | `base.group_user` | Create own requests, see own requests and those where they are an approver; approve/refuse when it is their turn |
| *Persetujuan / Manajer* `athera_approvals.group_manager` | `group_user` | All requests of allowed companies, configure types, **force approve** (logged in chatter) |

Every internal user gets *Pengguna* by default *(default)*. Record rules: own / approver / company.

## 3. Features
### 3a. Approval type (`athera.approval.category`)
Name, code prefix (sequence), icon/colour, description, company, active. Per optional field one setting *Wajib / Opsional / Tidak
dipakai*: Contact, Date, Period (from–to), Amount, Quantity, Reference, Location, Products; Document *Wajib / Opsional*.
Approval rule: default approvers (user, **level** 1…n, *wajib*, **minimum amount** — the approver only joins when the request
amount ≥ it), minimum approvals (warning when > approvers), **mode** *Bebas urutan* (all levels at once, as Enterprise) or
*Bertingkat* (level 2 starts only when level 1 is approved) *(default: Bertingkat for new types)*, option *Atasan karyawan*
(glue `hr`). Kind: *Umum* / *Permintaan Pembelian* (products → RFQs, glue purchase) / *Pesanan Pembelian* (PO gate) /
*Pembayaran Keluar* (payment gate). PO / payment kinds also hold a **minimum amount** (*Applies From Amount*); payment kinds an optional journal filter.
Default types in data (inactive except *Umum*): Umum, Perjalanan Dinas, Uang Muka / Kasbon, Kontrak, Permintaan Pembelian,
Persetujuan PO, Persetujuan Pembayaran *(default)*.

### 3b. Request (`athera.approval.request`)
Reference, type, subject, requester (default me), the type's optional fields, products (product, description, quantity, UoM),
attachments (document check on submit), approvers (copied from the type at submit; amount-filtered; requester can add more,
cannot remove a *wajib* one), state `new → pending → approved | refused`, `cancel`; chatter.
Approved = every *wajib* approver approved **and** approved count ≥ minimum (in *Bertingkat*: per level, last level done).
One refusal → *Ditolak* (reason required, wizard). Buttons: *Ajukan* (new), *Setujui* / *Tolak* (current approver),
*Tarik Kembali* (approver withdraws own decision while pending), *Batalkan* (requester/manager; confirmation),
*Kembalikan ke Draft* (refused/cancelled), *Setujui Paksa* (manager; confirmation; logged). Approved requests are not deleted
(archive only).

### 3c. Gates (glue modules, `auto_install`)
- `athera_approvals_purchase` (`athera_approvals` + `purchase`): **(a)** PO gate: on *Confirm*, a PO matching an active
  *Pesanan Pembelian* type (company, amount ≥ minimum in company currency) goes to CE *To Approve* and gets a request (amount,
  vendor, link); approved → `button_approve()`; refused → PO stays *To Approve* with a chatter note, *Cancel* as CE. Editing a
  PO after approval and confirming again needs a new request. **(b)** *Permintaan Pembelian*: approved request → button
  *Buat RFQ*: one draft RFQ per vendor (product's first vendor of the company, else the request's contact; a line with neither is refused with the product names), linked both ways.
- `athera_approvals_account` (`athera_approvals` + `account`): outgoing payment matching an active *Pembayaran Keluar* type →
  *Minta Persetujuan* creates the request; *Confirm* refused until approved (also from the *Register Payment* wizard, which
  posts at once: draft the payment instead); a changed amount needs a new request; approved → payment can be confirmed by any
  accountant (not posted automatically *(default)*).
- `athera_approvals_hr` (`athera_approvals` + `hr`): option *Atasan karyawan* (requester's employee manager's user as level 1,
  *wajib*).

## 4. Relations and buttons
Type → requests (smart button, count *to approve*); request ↔ PO / RFQs / payment (smart buttons both ways, counts); approver →
activity. Header buttons only per state and current user; no button duplicates CE (*Confirm*/*Approve* on PO stay CE).
`depends`: core = `mail`, `product` (product lines, UoM); everything else in glues.

## 5. Views, search and filter
- Request: list (amount total, optional columns), form (statusbar, approvers tab with status per level, products tab, chatter),
  kanban (by state, card colour per type), calendar (date / period), pivot, graph (count and amount by type/state/month).
  Search: reference, subject, requester, type, approver; filters *Perlu Saya Setujui* (default on *Untuk Disetujui* menu),
  *Pengajuan Saya*, Draft / Menunggu / Disetujui / Ditolak / Dibatalkan, this month; group-by type, state, requester, month.
- Type: list, form (fields grid, approvers with level/threshold), kanban (dashboard cards).
- Menus: *Persetujuan → Ikhtisar*, *Pengajuan Saya*, *Untuk Disetujui*, *Semua Pengajuan* (manager), *Konfigurasi → Jenis*.

## 6. Dashboard *Ikhtisar Persetujuan* (app home)
Kanban of active types: button *Ajukan Baru*, counts *perlu saya setujui*, *pengajuan saya menunggu*, *terlambat > 3 hari*;
manager card per company (`athera.approval.overview`): pending, approved/refused this month, average days to approve.
`overview_figures()` for Insight.

## 7. Indonesian / market-ready
English source strings + `i18n/id.po`; no client values (default types are generic data, editable); manifest complete,
`static/description/` (icon, `index.html`), guide `GUIDE.md`; clean uninstall of core and each glue (no column left on CE
tables; PO/payment gates gone with the glue).

## 8. Out of scope
Approval of other documents (sales quotations, expenses, leave: CE `hr_expense`/`hr_holidays` have their own), delegation /
out-of-office substitutes, approval by e-mail reply or WhatsApp link, e-signature, multi-currency thresholds beyond the company
currency conversion, budget check on approval (possible glue with `athera_budget` later).

## Checks (`make test`)
Type: field settings enforced on submit (required contact/amount/document missing → refused); sequence per type. Approvers:
amount threshold adds level-2 approver only ≥ minimum; *Bebas urutan*: approved when required + minimum met in any order;
*Bertingkat*: level 2 gets its activity only after level 1, approving out of turn refused; one refusal → refused (reason
needed); withdraw resets to pending; force approve by manager only (User → AccessError); requester cannot remove a required
approver. PO glue: PO under minimum confirms directly, over minimum → *To Approve* + request; approve → PO *Purchase Order*;
refused → stays *To Approve*; CE two-step still works without rules; purchase request → RFQs per vendor with links. Payment
glue: confirm refused before approval, allowed after. HR glue: manager added as level 1. Record rules (user sees own +
to-approve only). View helper (list/form/search/pivot/graph/kanban/calendar load, menus open as User), overview figures,
smart-button counts. Clean uninstall of each module.

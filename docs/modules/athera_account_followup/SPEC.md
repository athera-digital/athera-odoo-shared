# athera_account_followup — SPEC

Phase 5 step A4 (`docs/PHASE5.md`, track A, Finance app). Payment follow-up (penagihan) of overdue customer invoices:
levels, reminder e-mail, WhatsApp click-to-chat, log. Enterprise has this in `account_followup`; CE 20 has none of it.

## 1. Existing Odoo first
| CE / Athera has | Used as |
|---|---|
| `account.move(.line).no_followup` ("exclude from follow-up", CE field without any follow-up feature behind it) | Lines with it are never chased |
| Open receivable items (`amount_residual`, `date_maturity`, `reconciled`) | Overdue = posted, open, due date before today |
| `mail.template`, partner chatter, `mail.mail` queue | Reminder e-mail; each reminder is posted on the partner's chatter |
| `athera_laundry.wa_phone` rule (08… / +62 8… → 628…) | Same rule (own copy; no dependency on laundry) for wa.me links |
| Finance overview (`athera_finance`) | New figure *Customers to remind* |

New models: follow-up level, follow-up status (SQL view), follow-up log, send wizard. Reason: CE has no follow-up model.

## 2. Access
Finance User: see status and log, send reminders, postpone, block. Finance Manager: configure levels and the template.

## 3. Features
- **Levels** (`athera.followup.level`): name, sequence, days after due date, e-mail yes/no + template, WhatsApp yes/no + text
  (`{partner}`, `{amount}`, `{invoices}`, `{company}`), company (empty = all). Defaults: Reminder 1 (+3 days, e-mail + WhatsApp),
  Reminder 2 (+15), Final Notice (+30).
- **Follow-up status** (`athera.followup.partner`, SQL view, one row per customer and company with overdue items): overdue and total due
  amounts, oldest due date, days overdue, overdue documents, last level sent, next level, next action date, status
  *To do* / *Waiting* (postponed) / *Blocked* / *Up to date*. Next level = the highest level whose delay is reached and which is above the
  last level sent; the last level only counts while the last reminder is newer than the oldest overdue item (paid up → starts again).
  List, pivot, graph, search (status, level, days), row buttons *Send* (e-mail), *WhatsApp*, *Postpone 7 days*, *Overdue items*.
- **Send** (wizard on the selected rows): sends the level's e-mail (partners without e-mail are reported), writes the log, posts on the
  partner chatter and sets last level/date on the partner. WhatsApp opens `wa.me` with the level text for one customer and logs it.
- **Partner**: fields last level, last date, next action date, *Exclude from follow-up* (blocked), note; smart button to the log.
- **Log** (`athera.followup.log`): date, customer, level, channel (e-mail / WhatsApp), overdue amount, user; list, pivot, graph.
- Overview: *Customers to remind* (rows with status To do) on the Finance overview.

## 4. Out of scope
Automatic sending by cron, PDF letters, follow-up of vendor bills, interest/late fees.

## Checks (`make test`)
Status and next level by days overdue (2 → none, 10 → Reminder 1, 40 → Final Notice); send → mail queued to the partner e-mail, log,
partner last level, row *Up to date*; later reminder only when the next delay is reached; paid up then new overdue → starts again;
`no_followup` lines and blocked partners excluded / blocked; postpone → *Waiting*; WhatsApp URL with 628… and text; overview count;
views load; Finance User menus. Uninstall clean.

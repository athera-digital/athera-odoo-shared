# athera_helpdesk — SPEC

Phase 5 step B2 (`docs/PHASE5.md`, track B). Own app **Helpdesk**: support tickets per team, received by e-mail and the
customer portal, with **SLA policies in working hours** (first response and resolution), assignment, customer ratings,
auto-close and reports. Enterprise has this in `helpdesk`; CE 20 has no ticket model. Athera ERP needs it for its own
support SLA per segment (athera-infra DECISIONS F *SLA*: UMKM / Mid / Corporate, first response + critical fix).
Defaults accepted by the owner 2026-12-20 ("ok default").

## 1. Existing Odoo first (CE 20, image `20.0-0.14.0`)
| CE already has | Used as |
|---|---|
| `mail.thread`, `mail.activity.mixin`, `mail.alias.mixin` (`mail.alias`, `message_new` / `message_update`) | Ticket chatter; one e-mail alias per team: incoming mail → ticket, replies → same ticket |
| `portal.mixin`, `portal` controllers (`/my`, `/my/home` counters) | *My Tickets* for customers: list, ticket page with chatter, new ticket form, *Close* button |
| `rating.mixin` (`rating` module) + rating e-mail template pattern | Rating request when a ticket reaches a closed stage; rating shown in chatter and reports |
| `resource.calendar` (`plan_hours`, `get_work_hours_count`) + `resource.calendar.leaves` | SLA deadlines and response times in **working hours** with public holidays, in the **company timezone** (CE 20 calendars have no timezone of their own; use a *fixed* calendar) |
| `res.partner` (`category_id` tags, `commercial_partner_id`) | Customer; SLA by customer or by partner tag (e.g. tag *Segmen UMKM*) |
| `utm` not used; `ir.sequence` | Ticket reference per company (`HD/2026/00001`) *(default)* |

New models and reason (CE has no ticket model; `project.task` is skipped *(default)* because a ticket needs its own team,
alias, SLA, portal and rating rules, and a `project` dependency would put the Project app into every Helpdesk install):
`athera.helpdesk.team`, `athera.helpdesk.stage`, `athera.helpdesk.ticket`, `athera.helpdesk.tag`,
`athera.helpdesk.sla` (policy), `athera.helpdesk.sla.status` (one line per ticket and policy), `athera.helpdesk.overview`.

## 2. Users and access
| Group | Implies | Can |
|---|---|---|
| *Helpdesk / Pengguna* `athera_helpdesk.group_user` | `base.group_user` | Tickets of teams they can see (team visibility: members / all internal users), edit, reply, assign |
| *Helpdesk / Manajer* `athera_helpdesk.group_manager` | `group_user` | Teams, stages, SLA policies, tags, reports of all teams |
| portal / public | — | Portal: own tickets (commercial partner) only, create, reply, close (if the team allows), rate |

Record rules: team visibility, company; portal by `partner_id.commercial_partner_id`.

## 3. Features
### 3a. Team (`athera.helpdesk.team`)
Name, description (portal form), company, members (empty = every Helpdesk user), visibility *Anggota tim* / *Semua pengguna
internal*, e-mail alias, working calendar (default company calendar), stages (shared or per team), options: SLA policies on/off,
ratings on/off, customers may close from the portal, **auto-close** after N days without activity (default 7, into the team's
first closed stage; stages to watch selectable), **assignment** *Manual* / *Merata tiket terbuka* (fewest open tickets among
members) *(default: two methods; ticket-count and tag-based dispatch out of scope)*.

### 3b. Stage (`athera.helpdesk.stage`)
Name, sequence, teams, *Default for new teams*, *Folded / closed* flag (closed stage), rating e-mail template (on closed stages), e-mail template sent on
entering the stage (optional). Default stages: Baru, Dikerjakan, Menunggu Pelanggan, Selesai (closed), Dibatalkan (closed).

### 3c. Ticket (`athera.helpdesk.ticket`)
Reference, subject, description (HTML), team, stage (statusbar), assignee, customer (contact, company, e-mail, phone),
priority 0–3 (*Rendah, Sedang, Tinggi, Mendesak*; stars widget), tags, company, dates: created, assigned, **first response**
(first public message by an internal user to the customer), closed, last stage change; computed hours open, working hours
to first response / to close; SLA deadline (earliest open SLA line), SLA failed flag; rating (last); kanban state
(normal / blocked / ready). Buttons: *Ambil* (assign to me), *Tutup* (first closed stage), *Buka Lagi* (back to the first open
stage; SLA lines of policies not reached again become *berjalan*), smart buttons: customer's other tickets, SLA lines.

### 3d. SLA policy (`athera.helpdesk.sla`) — Athera adds the *first response* target
Name, team (required), company, criteria: minimum priority (*Prioritas minimal*), tags (any), customers (contacts/companies),
**partner tags** (customer or its company has the tag; for segments) *(default)*; **target**: *Respons pertama* (first
response by an internal user) **or** *Mencapai tahap* (reach stage, sequence ≥ that stage); time in **working hours** of the
team calendar (or a calendar on the policy, e.g. 24/7 for Corporate critical); excluded stages (time there does not count,
e.g. *Menunggu Pelanggan*).
Status line per ticket and policy: deadline, reached date, status *Berjalan / Tercapai / Gagal*, working hours to reach;
deadline recomputed when time is spent in excluded stages; failed when reached after the deadline or the deadline passes
(cron every 15 min *(default)* flags overdue lines and posts an activity to the assignee/team leader).
Default data (inactive, generic): no client values; the guide shows the DECISIONS F SLA table as example policies.

### 3e. Channels
E-mail alias per team; portal *Tiket Saya* + *Buat Tiket* (team chosen from teams open on the portal); internal create.
Website form, live chat, WhatsApp out of scope *(default)*.

### 3f. Ratings
`rating.mixin`: on entering a closed stage with a template, the customer gets the rating e-mail (*Puas / Biasa / Tidak puas*);
feedback page from CE `rating`; rating in chatter, on the ticket, team average (last 30 days).

## 4. Relations and buttons
Team → tickets (counts: open, unassigned, urgent, SLA failed), team → SLA policies; ticket ↔ SLA lines; customer (res.partner)
→ tickets smart button; ticket → customer's other tickets. Header buttons per stage and group. `depends`: `mail`, `portal`,
`rating`, `resource` (all CE base apps, no business app); glues later (timesheet, sale/after-sales, CRM) — out of B2.

## 5. Views, search and filter
- Ticket: kanban grouped by stage (priority stars, SLA deadline badge red/green, assignee avatar), list (optional columns),
  form (statusbar, chatter, SLA tab), calendar (SLA deadline), pivot, graph, activity. Search: reference, subject, customer,
  e-mail, assignee, team, tag; filters *Tiket Saya*, *Belum Ditugaskan*, *Terbuka*, *Ditutup*, *SLA Gagal*, *SLA Berjalan*,
  *Mendesak*, created this month; group-by team, stage, assignee, priority, customer, SLA deadline (day/week).
- SLA status analysis: list/pivot/graph of status lines (policy, team, assignee, status, working hours to reach).
- Team: kanban dashboard cards, form; Stage, Tag, SLA policy: list + form.
- Menus: *Helpdesk → Ikhtisar*, *Tiket* (Tiket Saya, Semua Tiket), *Laporan* (Analisis Tiket, Status SLA, Rating), *Konfigurasi*
  (Tim, Tahap, Label, Kebijakan SLA).

## 6. Dashboard *Ikhtisar Helpdesk* (app home)
Kanban of teams: open, unassigned, urgent, SLA failed, my tickets, average rating; buttons to each list; per company
(`athera.helpdesk.overview`): open, closed this month, SLA success rate this month, average working hours to first response
and to close. `overview_figures()` for Insight.

## 7. Indonesian / market-ready
English source strings + `i18n/id.po`; no client values; manifest complete, `static/description/` (icon, `index.html`),
`GUIDE.md`; clean uninstall (no column left on CE tables, alias records removed).

## 8. Out of scope
Website form, live chat, WhatsApp, Help Center / knowledge base, timesheets and billing of hours, after-sales (refund,
return, repair from a ticket), merge tickets, convert to lead, ticket-count and tag-based auto-assignment, time-off aware
assignment, multi-team SLA policies, SLA pause by customer reply detection beyond excluded stages.

## Checks (`make test`)
Alias: incoming e-mail → ticket in the team with customer found or created; reply → same ticket. Sequence per company.
SLA: policy matches by priority / tag / customer / partner tag; first-response deadline in working hours over a weekend and a
public holiday (`resource.calendar.leaves`); first public reply by an internal user → reached in time; internal note does not
count; reach-stage target; excluded stage shifts the deadline; overdue cron → failed + activity; reopening keeps failed lines,
resets reached ones. Assignment: *Merata* gives the member with fewest open tickets. Auto-close after N days, not before.
Portal: customer sees own company tickets only, creates, replies, closes when allowed (refused otherwise). Rating request on
closed stage with template. Record rules (member vs non-member, other company). View helper (list/form/kanban/calendar/
pivot/graph/search load, menus open as User), overview figures, smart-button counts. Clean uninstall.

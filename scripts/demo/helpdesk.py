# Helpdesk demo scenario (erp-product Phase 5 step B2.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/helpdesk.py
#
# Needs: athera_helpdesk installed.
# Creates the fictitious company "Servis Demo Athera" once (existing companies are not touched; timezone Asia/Jakarta,
# office calendar Mon–Fri 08–12 + 13–17 WIB with a fictitious company holiday on the Wednesday of the demo week), three
# demo users without password (team leader, two agents), two portal users of fictitious customers and two teams:
# - Dukungan Pelanggan: equal-open-tickets assignment, SLA policies per customer segment (tags Segmen UMKM / Segmen
#   Corporate: first response 4 h / 1 h; urgent tickets: reach Selesai within 8 h, *Menunggu Pelanggan* excluded),
#   ratings, portal with customer close, automatic closing after 7 days in *Menunggu Pelanggan*;
# - Implementasi: manual assignment, members only, no SLA.
# The demo week (a past Monday W, chosen so that W .. W+7 lie in one month) is replayed with frozen time:
# - T1 by e-mail (UMKM) answered after 2.5 working hours, solved, rated 5 by the customer;
# - T2 urgent from the portal (Corporate) on Tuesday 16:30: deadlines skip the Wednesday holiday, answered Thursday
#   08:15, waiting for the customer (8 h policy paused), customer replies on the portal, solved Friday 16:00 on time;
# - T3 by phone (UMKM): only an internal note, the SLA cron marks it failed and gives the agent an activity, answered
#   late, closed by the customer on the portal;
# - T4 (UMKM) answered at once, waiting for the customer, closed automatically 7 days later;
# - T5 (Implementasi): unassigned, *Ambil*, *Tutup*, *Buka Lagi*, *Tutup* again; the other agent cannot see it;
# - T6 created now (Corporate, high): first-response SLA running.
# Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check the end state only.
# Outgoing e-mails to the fictitious customers (notifications, rating requests) are cancelled, never sent.
from datetime import datetime, time, timedelta

from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError

COMPANY = "Servis Demo Athera"
TZ_OFFSET = timedelta(hours=7)  # WIB
USERS = {  # key: (login, name, group)
    "leader": ("servis.demo.leader", "Kepala Layanan (demo)", "athera_helpdesk.group_manager"),
    "agent1": ("servis.demo.agen1", "Agen Layanan 1 (demo)", "athera_helpdesk.group_user"),
    "agent2": ("servis.demo.agen2", "Agen Layanan 2 (demo)", "athera_helpdesk.group_user"),
}
UMKM, CORPORATE = "Segmen UMKM (demo)", "Segmen Corporate (demo)"
TOKO, WARUNG, KORPORASI = "CV Toko Maju Contoh (demo)", "Warung Makan Contoh (demo)", "PT Korporasi Contoh (demo)"
CONTACTS = {  # key: (name, e-mail, company, portal login)
    "rina": ("Rina (demo)", "rina@toko-maju-contoh.example", TOKO, None),
    "sari": ("Sari (demo)", "sari@warung-contoh.example", WARUNG, "sari@warung-contoh.example"),
    "dewi": ("Dewi (demo)", "dewi@korporasi-contoh.example", KORPORASI, "dewi@korporasi-contoh.example"),
}
SUPPORT, IMPLEMENTATION = "Dukungan Pelanggan (demo)", "Implementasi (demo)"
SLA_UMKM, SLA_CORPORATE, SLA_URGENT = (
    "UMKM respons 4 jam (demo)",
    "Corporate respons 1 jam (demo)",
    "Kritis 8 jam (demo)",
)
HOLIDAY = "Libur perusahaan (demo)"
T1, T2, T3 = "Faktur tidak bisa dicetak", "Server ERP tidak bisa diakses", "Laporan penjualan kosong"
T4, T5, T6 = "Lupa kata sandi", "Pelatihan modul persediaan", "Integrasi bank gagal sinkron"


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def refused(env, call, message, errors=(UserError,)):
    try:
        with env.cr.savepoint():
            call()
    except errors:
        check(True, message)
        return
    raise AssertionError(f"not refused: {message}")


def user(env, key):
    return env["res.users"].search([("login", "=", USERS[key][0])], limit=1)


def portal_user(env, key):
    return env["res.users"].search([("login", "=", CONTACTS[key][3])], limit=1)


def contact(env, key):
    return env["res.partner"].search([("email", "=", CONTACTS[key][1])], limit=1)


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def week_start(today):
    """Monday W of a past week such that W .. W+7 lie in one month (the overview counts this month)."""
    monday = today - timedelta(days=today.weekday() + 14)
    while monday.month != (monday + timedelta(days=7)).month:
        monday -= timedelta(days=7)
    return monday


def wib(week, day, hour, minute=0):
    """Naive UTC datetime of `day` days after Monday `week`, at hour:minute WIB."""
    return datetime.combine(week + timedelta(days=day), time(hour, minute)) - TZ_OFFSET


def created_at(ticket, when):
    """Set the creation time (Odoo takes it from the database clock) and restart the SLA deadlines from it."""
    ticket.env.cr.execute("UPDATE athera_helpdesk_ticket SET create_date = %s WHERE id = %s", (when, ticket.id))
    ticket.invalidate_recordset(["create_date"])
    ticket.sudo().sla_status_ids._start()


def line(ticket, policy):
    return ticket.sudo().sla_status_ids.filtered(lambda s: s.sla_id.name == policy)


def setup(env, week):
    idr = env.ref("base.IDR")
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Layanan No. 11 (fiktif)",
            "city": "Bandung",
            "phone": "022000011",
            "tz": "Asia/Jakarta",
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    calendar = env["resource.calendar"].create(
        {
            "name": "Kantor Servis Demo (Sen–Jum 08–17 WIB)",
            "company_id": company.id,
            "calendar_type": "fixed",
            "attendance_ids": [Command.clear()]
            + [
                Command.create({"dayofweek": str(day), "hour_from": start, "hour_to": end})
                for day in range(5)
                for start, end in ((8, 12), (13, 17))
            ],
        }
    )
    company.resource_calendar_id = calendar
    env["resource.calendar.leaves"].create(
        {
            "name": HOLIDAY,
            "calendar_id": calendar.id,
            "company_id": company.id,
            "date_from": wib(week, 2, 0),
            "date_to": wib(week, 2, 23, 59),
        }
    )
    for login, name, group in USERS.values():
        env["res.users"].with_context(no_reset_password=True).create(
            {
                "login": login,
                "name": name,
                "company_id": company.id,
                "company_ids": [Command.set(company.ids)],
                "notification_type": "inbox",
                "group_ids": [Command.set((env.ref("base.group_user") | env.ref(group)).ids)],
            }
        )
    segments = {name: env["res.partner.category"].create({"name": name}) for name in (UMKM, CORPORATE)}
    companies = {
        name: env["res.partner"].create(
            {
                "name": name,
                "is_company": True,
                "company_id": company.id,
                "country_id": env.ref("base.id").id,
                "category_id": [Command.set(segments[segment].ids)],
            }
        )
        for name, segment in ((TOKO, UMKM), (WARUNG, UMKM), (KORPORASI, CORPORATE))
    }
    for name, email, parent, portal_login in CONTACTS.values():
        partner = env["res.partner"].create(
            {"name": name, "email": email, "parent_id": companies[parent].id, "company_id": company.id}
        )
        if portal_login:
            env["res.users"].with_context(no_reset_password=True).create(
                {
                    "login": portal_login,
                    "partner_id": partner.id,
                    "company_id": company.id,
                    "company_ids": [Command.set(company.ids)],
                    "group_ids": [Command.set(env.ref("base.group_portal").ids)],
                }
            )
    leader, agent1, agent2 = (user(env, k) for k in ("leader", "agent1", "agent2"))
    Team = env["athera.helpdesk.team"]
    support = Team.create(
        {
            "name": SUPPORT,
            "company_id": company.id,
            "leader_id": leader.id,
            "member_ids": [Command.set((agent1 | agent2).ids)],
            "calendar_id": calendar.id,
            "assign_method": "balanced",
            "use_rating": True,
            "portal_close": True,
            "auto_close": True,
            "auto_close_days": 7,
            "auto_close_stage_ids": [Command.set(env.ref("athera_helpdesk.stage_waiting").ids)],
        }
    )
    Team.create(
        {
            "name": IMPLEMENTATION,
            "company_id": company.id,
            "leader_id": leader.id,
            "member_ids": [Command.set(agent1.ids)],
            "visibility": "members",
            "calendar_id": calendar.id,
            "use_sla": False,
            "use_portal": False,
        }
    )
    solved = env.ref("athera_helpdesk.stage_solved")
    env["athera.helpdesk.sla"].create(
        [
            {
                "name": SLA_UMKM,
                "team_id": support.id,
                "partner_category_ids": [Command.set(segments[UMKM].ids)],
                "target": "first_response",
                "time": 4,
            },
            {
                "name": SLA_CORPORATE,
                "team_id": support.id,
                "partner_category_ids": [Command.set(segments[CORPORATE].ids)],
                "target": "first_response",
                "time": 1,
            },
            {
                "name": SLA_URGENT,
                "team_id": support.id,
                "priority": "3",
                "target": "stage",
                "stage_id": solved.id,
                "time": 8,
                "exclude_stage_ids": [Command.set(env.ref("athera_helpdesk.stage_waiting").ids)],
            },
        ]
    )
    return company


def reply(ticket, who, body):
    ticket.with_user(who).message_post(body=body, message_type="comment", subtype_xmlid="mail.mt_comment")


def scenario(env, company, week):
    Ticket = env["athera.helpdesk.ticket"]
    support = find(env, "athera.helpdesk.team", SUPPORT, company)
    implementation = find(env, "athera.helpdesk.team", IMPLEMENTATION, company)
    leader, agent1, agent2 = (user(env, k) for k in ("leader", "agent1", "agent2"))
    waiting = env.ref("athera_helpdesk.stage_waiting")
    progress = env.ref("athera_helpdesk.stage_in_progress")
    solved = env.ref("athera_helpdesk.stage_solved")

    # Monday 09:00: T4 created by the agent from a phone call, answered at once, then waiting for the customer.
    with freeze_time(wib(week, 0, 9)):
        t4 = Ticket.with_user(agent1).create({"name": T4, "team_id": support.id, "partner_id": contact(env, "rina").id})
        created_at(t4, wib(week, 0, 9))
    check(t4.user_id == agent1, f"{t4.number}: equal open tickets → {agent1.name} (0 open each, lowest id)")
    with freeze_time(wib(week, 0, 9, 30)):
        reply(t4, agent1, "Silakan kirim tangkapan layar halaman login.")
        t4.with_user(agent1).stage_id = waiting
    check(
        line(t4, SLA_UMKM).status == "reached" and t4.hours_first_response == 0.5,
        f"{t4.number}: UMKM first response after 0.5 working hours → reached",
    )

    # Monday 10:00: T1 by e-mail; answered 13:30 (lunch break not counted), solved 15:00, rated by the customer.
    raw = (
        f"From: Rina <{CONTACTS['rina'][1]}>\r\nTo: dukungan@servis-demo.example\r\n"
        f"Subject: {T1}\r\nMessage-ID: <t1-servis-demo@toko-maju-contoh.example>\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n\r\nSaat cetak faktur muncul layar kosong.\r\n"
    )
    with freeze_time(wib(week, 0, 10)):
        t1 = env["mail.thread"].message_process(Ticket._name, raw, custom_values={"team_id": support.id})
        created_at(t1, wib(week, 0, 10))
    check(
        t1.partner_id == contact(env, "rina") and t1.name == T1 and not t1.date_first_response,
        f"{t1.number}: from e-mail, customer found by address, customer mail is no response",
    )
    check(t1.user_id == agent2, f"{t1.number}: equal open tickets → {agent2.name} ({agent1.name} has {t4.number})")
    check(
        line(t1, SLA_UMKM).deadline == wib(week, 0, 15),
        f"{t1.number}: UMKM deadline Monday 15:00 WIB (10–12 + 13–15)",
    )
    with freeze_time(wib(week, 0, 13, 30)):
        reply(t1, agent2, "Mohon perbarui driver printer, lalu coba cetak ulang.")
    with freeze_time(wib(week, 0, 15)):
        t1.with_user(agent2).action_close()
    rating = t1.sudo().rating_ids
    check(t1.stage_id == solved and len(rating) == 1, f"{t1.number}: solved, rating request created")
    t1.sudo().rating_apply(5, token=rating.access_token, feedback="Cepat dan jelas, terima kasih.")
    check(
        t1.hours_first_response == 2.5 and t1.hours_close == 4.0 and line(t1, SLA_UMKM).status == "reached",
        f"{t1.number}: first response 2.5 h, closed after 4.0 working hours, SLA reached, rated {rating.rating:.0f}",
    )

    # Tuesday 16:30: T2 urgent from the portal (Corporate); Wednesday is a holiday.
    dewi = portal_user(env, "dewi")
    with freeze_time(wib(week, 1, 16, 30)):
        t2 = (
            Ticket.with_user(dewi)
            .sudo()
            .with_company(company)
            .create({"name": T2, "team_id": support.id, "partner_id": dewi.partner_id.id, "priority": "3"})
        )
        created_at(t2, wib(week, 1, 16, 30))
    check(t2.user_id == agent2, f"{t2.number}: from the portal, equal open tickets → {agent2.name}")
    check(
        line(t2, SLA_CORPORATE).deadline == wib(week, 3, 8, 30)
        and line(t2, SLA_URGENT).deadline == wib(week, 3, 16, 30),
        f"{t2.number}: holiday skipped: Corporate 1 h → Thursday 08:30, urgent 8 h → Thursday 16:30 WIB",
    )
    check(not line(t1, SLA_URGENT) and not line(t2, SLA_UMKM), "policies match by segment and priority only")
    with freeze_time(wib(week, 3, 8, 15)):
        reply(t2, agent2, "Kami sedang memeriksa server, mohon tunggu.")
    with freeze_time(wib(week, 3, 9)):
        t2.with_user(agent2).stage_id = waiting
    check(
        line(t2, SLA_CORPORATE).status == "reached" and line(t2, SLA_URGENT).date_paused,
        f"{t2.number}: answered Thursday 08:15 (reached), waiting for the customer → urgent SLA paused",
    )

    # Thursday 14:00: T3 by phone (UMKM, medium); only an internal note.
    with freeze_time(wib(week, 3, 14)):
        t3 = Ticket.with_user(agent1).create(
            {"name": T3, "team_id": support.id, "partner_id": contact(env, "sari").id, "priority": "1"}
        )
        created_at(t3, wib(week, 3, 14))
    check(t3.user_id == agent1, f"{t3.number}: equal open tickets (1 each) → {agent1.name}")
    with freeze_time(wib(week, 3, 15)):
        t3.with_user(agent1).message_post(body="Cek filter tanggal di laporan.", subtype_xmlid="mail.mt_note")
    check(not t3.date_first_response, f"{t3.number}: an internal note is no response")

    # Friday: SLA cron, customer reply on T2, late answer on T3, customer closes T3, T2 solved.
    with freeze_time(wib(week, 4, 10)):
        env["athera.helpdesk.sla.status"]._cron_check_deadlines()
    late = line(t3, SLA_UMKM)
    activity = t3.sudo().activity_ids.filtered(lambda a: a.user_id == agent1)
    check(
        late.status == "failed" and late.deadline == wib(week, 4, 9) and activity and t3.sla_failed,
        f"{t3.number}: deadline Friday 09:00 missed → cron marks failed, activity for {agent1.name}",
    )
    with freeze_time(wib(week, 4, 10)):
        t2.with_user(dewi).message_post(
            body="Sudah kami restart, masih gagal.", message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        t2.with_user(agent2).stage_id = progress
    check(
        line(t2, SLA_URGENT).deadline == wib(week + timedelta(days=7), 0, 8, 30)
        and not line(t2, SLA_URGENT).date_paused,
        f"{t2.number}: back in progress Friday 10:00, 6.5 h left → deadline next Monday 08:30 WIB",
    )
    with freeze_time(wib(week, 4, 11)):
        reply(t3, agent1, "Filter tanggal sudah kami perbaiki, silakan cek kembali.")
    check(
        late.status == "failed" and t3.hours_first_response == 6.0,
        f"{t3.number}: answered after 6 working hours, SLA stays failed",
    )
    sari = portal_user(env, "sari")
    check(
        Ticket.with_user(sari).search([]) == t3,
        f"portal: {CONTACTS['sari'][0]} sees only her company's ticket {t3.number}",
    )
    refused(
        env,
        lambda: t2.with_user(sari).check_access("read"),
        "portal: another customer's ticket is refused",
        errors=(AccessError,),
    )
    with freeze_time(wib(week, 4, 14)):
        t3.with_user(sari).sudo().action_portal_close()  # as the portal controller does
    check(
        t3.stage_id == solved and t3.hours_close == 8.0,
        f"{t3.number}: closed by the customer on the portal after 8 working hours",
    )
    with freeze_time(wib(week, 4, 16)):
        t2.with_user(agent2).action_close()
    check(
        line(t2, SLA_URGENT).status == "reached" and t2.hours_close == 15.5,
        f"{t2.number}: solved Friday 16:00 before the moved deadline (reached), 15.5 working hours",
    )

    # T5: Implementasi team, manual assignment, members only.
    with freeze_time(wib(week, 1, 9)):
        t5 = Ticket.with_user(leader).create(
            {"name": T5, "team_id": implementation.id, "partner_id": contact(env, "dewi").id}
        )
        created_at(t5, wib(week, 1, 9))
    check(not t5.user_id and not t5.sla_status_ids, f"{t5.number}: manual team, unassigned, no SLA")
    with freeze_time(wib(week, 1, 9, 10)):
        t5.with_user(agent1).action_assign_to_me()
    with freeze_time(wib(week, 1, 11)):
        t5.with_user(agent1).action_close()
    with freeze_time(wib(week, 3, 10)):
        t5.with_user(agent1).action_reopen()
    check(not t5.is_closed and t5.hours_close == 0.0, f"{t5.number}: Ambil → Tutup → Buka Lagi")
    with freeze_time(wib(week, 3, 15)):
        t5.with_user(agent1).action_close()
    check(t5.user_id == agent1 and t5.hours_close == 13.0, f"{t5.number}: closed again, 13 working hours")
    check(
        not Ticket.with_user(agent2).search([("id", "=", t5.id)]),
        f"{t5.number}: members-only team hidden from {agent2.name}",
    )

    # Next Monday 10:00: automatic closing of T4 (7 days in Menunggu Pelanggan).
    with freeze_time(wib(week + timedelta(days=7), 0, 10)):
        env["athera.helpdesk.team"]._cron_auto_close()
    check(
        t4.stage_id == solved and t4.hours_close == 33.0,
        f"{t4.number}: closed automatically after 7 days without activity (33 working hours)",
    )

    # T6: created now, first response still running.
    t6 = Ticket.with_user(agent2).create(
        {"name": T6, "team_id": support.id, "partner_id": contact(env, "dewi").id, "priority": "2"}
    )
    check(
        line(t6, SLA_CORPORATE).status == "ongoing" and not line(t6, SLA_URGENT) and t6.sla_deadline,
        f"{t6.number}: open now, Corporate first response running (deadline {t6.sla_deadline} UTC)",
    )
    check(support.open_count == 1 and support.sla_count == 3, "team card: 1 open, 3 SLA policies")

    # Fictitious customers: cancel queued e-mails (notifications, rating requests) instead of sending them.
    partners = env["res.partner"].search([("company_id", "=", company.id)])
    mails = (
        env["mail.mail"]
        .sudo()
        .search([("recipient_ids", "in", partners.ids), ("state", "in", ("outgoing", "exception"))])
    )
    mails.write({"state": "cancel"})
    check(True, f"{len(mails)} e-mails to fictitious customers cancelled, not sent")


def verify(env, company):
    Ticket = env["athera.helpdesk.ticket"]
    tickets = {
        name: Ticket.search([("name", "=", name), ("company_id", "=", company.id)]) for name in (T1, T2, T3, T4, T5, T6)
    }
    check(all(len(t) == 1 for t in tickets.values()), "6 demo tickets " + ", ".join(t.number for t in tickets.values()))
    week = (tickets[T4].create_date + TZ_OFFSET).date()
    t1, t2, t3, t4, t5 = (tickets[n] for n in (T1, T2, T3, T4, T5))
    rating = t1.sudo().rating_ids
    check(
        line(t1, SLA_UMKM).status == "reached" and rating.consumed and rating.rating == 5,
        f"{t1.number}: SLA reached, rated 5",
    )
    check(
        {s.sla_id.name: s.status for s in t2.sudo().sla_status_ids}
        == {SLA_CORPORATE: "reached", SLA_URGENT: "reached"},
        f"{t2.number}: both SLA lines reached (holiday and waiting time not counted)",
    )
    check(line(t3, SLA_UMKM).status == "failed" and t3.is_closed, f"{t3.number}: SLA failed, closed by the customer")
    check(t4.is_closed and line(t4, SLA_UMKM).status == "reached", f"{t4.number}: SLA reached, closed automatically")
    check(t5.is_closed and not t5.sla_status_ids, f"{t5.number}: closed, no SLA")
    check(
        partner_count(env, KORPORASI) == 3,
        f"{KORPORASI}: smart button 3 tickets ({t2.number}, {t5.number}, {tickets[T6].number})",
    )
    with freeze_time(wib(week + timedelta(days=7), 0, 10)):
        env["athera.helpdesk.overview"].with_context(allowed_company_ids=[company.id]).action_open()
        overview = env["athera.helpdesk.overview"].search([("company_id", "=", company.id)])
        [figures] = overview.overview_figures()
    # T6 stays open: once its deadline passes, the daily job marks its SLA failed (4 met of 6 instead of 4 of 5).
    t6_failed = tickets[T6].sudo().sla_status_ids.filtered(lambda s: s.status == "failed")
    check(
        figures["closed_month"] == 5
        and round(figures["sla_success_rate"], 2) == (66.67 if t6_failed else 80.0)
        and figures["avg_first_response"] == 2.4375
        and figures["avg_close"] == 14.7,
        f"overview at the demo month: closed {figures['closed_month']}, SLA met {figures['sla_success_rate']:.0f} %, "
        f"first response {figures['avg_first_response']:.2f} h, close {figures['avg_close']:.2f} h",
    )
    for model, views in (
        ("athera.helpdesk.ticket", ("list", "form", "kanban", "calendar", "pivot", "graph", "search", "activity")),
        ("athera.helpdesk.sla.status", ("list", "pivot", "graph", "search")),
        ("athera.helpdesk.team", ("kanban", "form")),
    ):
        for view in views:
            env[model].get_view(view_type=view)
    check(True, "ticket, SLA status and team views load")


def partner_count(env, name):
    return env["res.partner"].search([("name", "=", name)], limit=1).athera_ticket_count


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    module = env["ir.module.module"].sudo().search([("name", "=", "athera_helpdesk")])
    check(module.state == "installed", "module athera_helpdesk installed")
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        week = week_start(fields.Date.context_today(env["res.users"]))
        company = setup(env(su=True), week)
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        scenario(env, company, week)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

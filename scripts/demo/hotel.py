# Hotel demo scenario (erp-product Phase 6 step H.3, docs/PHASE6.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/hotel.py
#
# Needs: point_of_sale, athera_l10n_id_reports, athera_l10n_id_pph_final, athera_hotel, athera_hotel_pos installed.
# Creates the fictitious non-PKP company "Hotel Demo Athera" (PPh Final 0.5 % + PBJT 10 %) once (existing
# companies are not touched): 8 rooms in 2 room types, one room out of order for a night; the hotel date
# starts 3 days ago. Walk-in, OTA (foreign guest) and corporate reservations are checked in (deposit in
# cash); the OTA guest charges a restaurant bill to the room in POS; a phone booking never arrives
# (no-show fee); night audit for 3 nights; check-out paid in cash (walk-in) and by "QRIS (statis)" (OTA,
# with the POS charge), the corporate folio goes to the city ledger; housekeeping cleans and inspects;
# APOA foreign guest list; month-end PPh Final. Then checks every step and prints "CHECK ok ..." lines.
# Run it again to re-check only.
import calendar
import io
import zipfile
from datetime import timedelta

from odoo import Command, fields

COMPANY = "Hotel Demo Athera"
CONFIG = "Resto Hotel Demo"
QRIS = "QRIS (statis)"
ROOM_CHARGE = "Tagih ke kamar"
DAYS_BACK = 3  # the hotel date starts 3 days ago: 3 nights are audited up to today
# room type: (price per night, capacity, rooms)
ROOM_TYPES = {
    "Standard (demo)": (450_000, 2, ["101", "102", "103", "104", "105", "106"]),
    "Deluxe (demo)": (750_000, 3, ["201", "202"]),
}
BLOCK = ("106", 1, "AC diperbaiki (demo)")  # room, night offset, reason
MENU = {"Nasi Goreng Spesial (demo)": (45_000, 2), "Es Jeruk (demo)": (15_000, 2)}  # price, qty ordered
CORPORATE = "PT Klien Korporat Contoh (demo)"
# key: guest, booking source, room type, rooms (pre-assigned or None), arrival offset, nights, extra
RESERVATIONS = {
    "walk_in": ("Pak Andi Wijaya (demo)", "walk_in", "Standard (demo)", ["101"], 0, 2, {}),
    "ota": (
        "Emma Clarke (demo)",
        "ota",
        "Deluxe (demo)",
        [None],
        0,
        3,
        {"athera_agent_name": "OTA Contoh (demo)", "athera_commission": 15},
    ),
    "corporate": ("Ibu Sinta Rahma (demo)", "corporate", "Standard (demo)", ["102", "103"], 0, 3, {}),
    "no_show": ("Pak Rudi Hartono (demo)", "phone", "Deluxe (demo)", [None], 1, 2, {}),
}
WALK_IN_DEPOSIT = 300_000
CORPORATE_GUESTS = ["Ibu Sinta Rahma (demo)", "Pak Dedi Kurnia (demo)"]
PASSPORT = "PA9876543"


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def folio(env, company, key):
    guest = RESERVATIONS[key][0]
    partner = CORPORATE if key == "corporate" else guest
    return env["sale.order"].search(
        [("partner_id.name", "=", partner), ("company_id", "=", company.id), ("athera_is_hotel", "=", True)], limit=1
    )


def price(key):
    _guest, _source, room_type, rooms, _start, nights, _extra = RESERVATIONS[key]
    return ROOM_TYPES[room_type][0] * nights * len(rooms)


def setup(env, today):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Wisata No. 8 (fiktif)",
            "city": "Yogyakarta",
            "phone": "0274000008",
            "email": "hotel-demo@example.com",
            "vat": "0000000000000008",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    if not env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1):
        # CE 20 creates none for a company made in odoo shell (logistics.py finding); POS needs one
        env["stock.warehouse"].create({"name": "Hotel Demo", "code": "HDA", "company_id": company.id})
    company.write({"athera_pbjt_rate": 10})
    company.action_athera_create_pbjt_tax()

    accounts = env["account.account"].with_company(company)
    tax_expense = accounts.create({"code": "69990001", "name": "Beban PPh Final (demo)", "account_type": "expense"})
    tax_payable = accounts.create(
        {"code": "21990001", "name": "Utang PPh Final (demo)", "account_type": "liability_current"}
    )
    misc = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)
    company.write(
        {
            "athera_pph_final_type": "pt_perorangan",
            "athera_pph_final_start_year": today.year,
            "athera_pph_final_journal_id": misc.id,
            "athera_pph_final_expense_account_id": tax_expense.id,
            "athera_pph_final_payable_account_id": tax_payable.id,
            "athera_hotel_date": company._athera_today() - timedelta(days=DAYS_BACK),
            "athera_hotel_no_show_fee": True,
        }
    )
    # Plain bank journal: the guest scans the printed QRIS sticker (DECISIONS 2026-12-16, as release1.py).
    qris = env["account.journal"].create({"name": QRIS, "type": "bank", "code": "QRIS", "company_id": company.id})

    Room = env["athera.hotel.room"]
    for name, (list_price, capacity, rooms) in ROOM_TYPES.items():
        room_type = env["product.template"].create(
            {
                "name": name,
                "athera_is_room_type": True,
                "list_price": list_price,
                "athera_capacity_adults": capacity,
                "company_id": company.id,
            }
        )
        Room.create([{"name": n, "floor": n[0], "room_type_id": room_type.id, "company_id": company.id} for n in rooms])
    room, offset, reason = BLOCK
    start = company.athera_hotel_date + timedelta(days=offset)
    env["athera.hotel.room.block"].create(
        {
            "room_id": find(env, "athera.hotel.room", room, company).id,
            "date_from": start,
            "date_to": start + timedelta(days=1),
            "reason": reason,
        }
    )

    pbjt = company.athera_pbjt_tax_id
    for name, (list_price, _qty) in MENU.items():
        env["product.product"].create(
            {
                "name": name,
                "type": "consu",
                "list_price": list_price,
                "available_in_pos": True,
                "taxes_id": [Command.set(pbjt.ids)],
                "company_id": company.id,
            }
        )
    cash = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    methods = env["pos.payment.method"].create(
        [
            {"name": "Tunai", "type": "cash", "journal_id": cash.id, "company_id": company.id},
            {"name": QRIS, "type": "bank", "journal_id": qris.id, "company_id": company.id},
            {"name": ROOM_CHARGE, "type": "pay_later", "athera_hotel_room_charge": True, "company_id": company.id},
        ]
    )
    env["pos.config"].create(
        {"name": CONFIG, "company_id": company.id, "payment_method_ids": [Command.set(methods.ids)]}
    )

    Partner = env["res.partner"]
    indonesia = env.ref("base.id")
    Partner.create(
        {
            "name": CORPORATE,
            "is_company": True,
            "city": "Jakarta",
            "email": "fo@klien.example",
            "company_id": company.id,
        }
    )
    for key, (guest, *_rest) in RESERVATIONS.items():
        foreign = key == "ota"
        Partner.create(
            {
                "name": guest,
                "country_id": env.ref("base.au").id if foreign else indonesia.id,
                "phone": False if foreign else f"0812-0000-01{len(guest):02d}",
                "email": "emma.clarke@example.com" if foreign else False,
                "company_id": company.id,
            }
        )
    Partner.create({"name": CORPORATE_GUESTS[1], "country_id": indonesia.id, "company_id": company.id})
    return company


def reserve(env, company):
    hotel_date = company.athera_hotel_date
    for key, (guest, source, room_type, rooms, offset, nights, extra) in RESERVATIONS.items():
        partner = find(env, "res.partner", CORPORATE if key == "corporate" else guest, company)
        variant = find(env, "product.template", room_type, company).product_variant_id
        arrival = hotel_date + timedelta(days=offset)
        order = env["sale.order"].create(
            {
                "partner_id": partner.id,
                "company_id": company.id,
                "athera_is_hotel": True,
                "athera_source": source,
                "athera_arrival": arrival,
                "athera_departure": arrival + timedelta(days=nights),
                "athera_stay_ids": [
                    Command.create(
                        {
                            "room_type_id": variant.id,
                            "room_id": find(env, "athera.hotel.room", room, company).id if room else False,
                        }
                    )
                    for room in rooms
                ],
                **extra,
            }
        )
        order.action_confirm()


def checkin(env, stay, **values):
    action = stay.action_checkin()
    wizard = env["athera.hotel.checkin.wizard"].browse(action["res_id"])
    wizard.write(values)
    wizard.action_confirm()


def arrivals(env, company):
    cash = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    walk_in = folio(env, company, "walk_in")
    checkin(
        env,
        walk_in.athera_stay_ids,
        id_number="3471000000000001",
        deposit_amount=WALK_IN_DEPOSIT,
        journal_id=cash.id,
    )
    ota = folio(env, company, "ota")
    checkin(
        env,
        ota.athera_stay_ids,
        room_id=find(env, "athera.hotel.room", "201", company).id,
        id_type="passport",
        id_number=PASSPORT,
        birth_date="1988-04-12",
    )
    corporate = folio(env, company, "corporate")
    for n, (stay, guest) in enumerate(zip(corporate.athera_stay_ids.sorted("id"), CORPORATE_GUESTS, strict=True)):
        checkin(
            env,
            stay,
            guest_id=find(env, "res.partner", guest, company).id,
            id_number=f"317100000000001{n}",
        )


def restaurant(env, company):
    """The OTA guest's dinner, charged to the room; the session is closed before check-out."""
    config = find(env, "pos.config", CONFIG, company)
    config.open_ui()
    session = config.current_session_id
    session.set_opening_control(0, "Demo")
    currency = company.currency_id
    lines = []
    for name, (list_price, qty) in MENU.items():
        product = find(env, "product.product", name, company)
        taxes = product.taxes_id.compute_all(list_price, currency, qty, product=product)
        lines.append(
            {
                "product_id": product.id,
                "qty": qty,
                "price_unit": list_price,
                "price_subtotal": taxes["total_excluded"],
                "price_subtotal_incl": taxes["total_included"],
                "tax_ids": [Command.set(product.taxes_id.ids)],
            }
        )
    untaxed = sum(values["price_subtotal"] for values in lines)
    total = sum(values["price_subtotal_incl"] for values in lines)
    method = config.payment_method_ids.filtered(lambda pm: pm.name == ROOM_CHARGE)
    uuid = f"hotel-demo-{company.id}-1"
    env["pos.order"].sync_from_ui(
        [
            {
                "uuid": uuid,
                "name": f"Order {uuid}",
                "session_id": session.id,
                "company_id": company.id,
                "partner_id": find(env, "res.partner", RESERVATIONS["ota"][0], company).id,
                "pricelist_id": config.pricelist_id.id,
                "user_id": env.uid,
                "date_order": fields.Datetime.to_string(fields.Datetime.now()),
                "amount_tax": total - untaxed,
                "amount_total": total,
                "amount_paid": total,
                "amount_return": 0,
                "lines": [Command.create(values) for values in lines],
                "payment_ids": [
                    Command.create({"amount": total, "name": fields.Datetime.now(), "payment_method_id": method.id})
                ],
            }
        ]
    )
    result = session.close_session_from_ui()
    if result.get("status") is False:
        raise AssertionError(f"POS close refused: {result}")


def audit(env, company):
    env["athera.hotel.audit.wizard"].create({"company_id": company.id}).action_run()


def checkout(env, order, journal=None):
    action = order.action_athera_checkout()
    wizard = env["athera.hotel.checkout.wizard"].browse(action["res_id"])
    if journal:
        wizard.journal_id = journal
    wizard.action_confirm()


def operate(env, company):
    reserve(env, company)
    arrivals(env, company)  # hotel date D0
    restaurant(env, company)
    audit(env, company)  # night D0
    audit(env, company)  # night D1: the phone booking did not arrive -> no-show fee
    cash = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    checkout(env, folio(env, company, "walk_in"), cash)  # hotel date D2
    room = find(env, "athera.hotel.room", "101", company)
    room.action_set_clean()
    room.action_set_inspected()
    audit(env, company)  # night D2 -> hotel date = today
    checkout(env, folio(env, company, "ota"), find(env, "account.journal", QRIS, company))
    checkout(env, folio(env, company, "corporate"))  # city ledger: invoiced to the company, paid later
    no_show = folio(env, company, "no_show")
    no_show._create_invoices().action_post()  # the no-show fee is billed to the guest
    ota = folio(env, company, "ota").athera_stay_ids
    ota.action_apoa_export()
    ota.action_apoa_mark_reported()
    today = folio(env, company, "walk_in").invoice_ids[-1:].invoice_date  # the month the folios were invoiced
    move_id = env["athera.pph.final"].create_draft_entry(today.year, today.month, company.id)
    env["account.move"].browse(move_id).action_post()


def verify(env, company):
    currency = company.currency_id

    def same(a, b):
        return currency.compare_amounts(a, b) == 0

    audits = env["athera.hotel.audit"].search([("company_id", "=", company.id)], order="date")
    d0 = audits[:1].date
    end = d0 + timedelta(days=DAYS_BACK)  # hotel date after the 3 audits
    today = folio(env, company, "walk_in").invoice_ids[-1:].invoice_date  # accounting month of the demo
    rooms = env["athera.hotel.room"].search([("company_id", "=", company.id)])
    check(
        len(rooms) == 8 and len(rooms.room_type_id) == 2 and company.athera_hotel_date == end,
        f"{len(rooms)} rooms in {len(rooms.room_type_id)} room types, hotel date {company.athera_hotel_date}",
    )
    pbjt = company.athera_pbjt_tax_id
    for room_type in rooms.room_type_id:
        check(
            room_type.taxes_id == pbjt and room_type.invoice_policy == "delivery",
            f"  {room_type.name}: {room_type.list_price:,.0f}/malam, {pbjt.name} only (non-PKP: no PPN)",
        )

    check(
        audits.mapped("date") == [d0 + timedelta(days=n) for n in range(DAYS_BACK)]
        and audits.mapped("nights_posted") == [4, 4, 3]
        and audits.mapped("no_show_count") == [0, 1, 0]
        and audits.mapped("rooms_available") == [8, 7, 8],
        f"night audit {len(audits)} nights: posted {audits.mapped('nights_posted')}, "
        f"no-show {audits.mapped('no_show_count')}, rooms available {audits.mapped('rooms_available')}",
    )
    stats = env["athera.hotel.overview"].stats(company, d0, end)
    revenue_nights = 3 * 450_000 + 750_000 + 3 * 450_000 + 750_000 + 2 * 450_000 + 750_000
    check(
        (stats["rooms_available"], stats["rooms_sold"]) == (23, 11)
        and same(stats["revenue"], revenue_nights)
        and round(stats["occupancy"], 2) == round(1100 / 23, 2)
        and same(stats["adr"], revenue_nights / 11)
        and same(stats["revpar"], revenue_nights / 23),
        f"okupansi {stats['occupancy']:.2f} % ({stats['rooms_sold']}/{stats['rooms_available']}), "
        f"ADR {stats['adr']:,.0f}, RevPAR {stats['revpar']:,.0f}",
    )

    walk_in = folio(env, company, "walk_in")
    payments = walk_in.athera_payment_ids
    total = price("walk_in") * 1.1
    check(
        walk_in.athera_hotel_status == "checked_out"
        and same(walk_in.athera_balance, 0)
        and set(payments.journal_id.mapped("type")) == {"cash"}
        and same(sum(payments.mapped("amount")), total),
        f"walk-in {walk_in.name}: deposit {WALK_IN_DEPOSIT:,} + check-out tunai = {total:,.0f} (2 malam + PBJT)",
    )
    html = (
        env["ir.actions.report"]
        ._render_qweb_html("athera_hotel.action_report_registration", walk_in.athera_stay_ids.ids)[0]
        .decode()
    )
    check("3471000000000001" in html, "  registration card printed with the guest ID")
    url = walk_in.action_athera_whatsapp()["url"]
    check(url.startswith("https://wa.me/62812") and walk_in.name in url, f"  wa.me confirmation {url[:34]}…")
    room = find(env, "athera.hotel.room", "101", company)
    check(room.hk_status == "inspected", "  room 101 cleaned after check-out, inspected by the manager")

    ota = folio(env, company, "ota")
    pos_order = env["pos.order"].search([("athera_hotel_stay_id", "in", ota.athera_stay_ids.ids)])
    food = sum(list_price * qty for list_price, qty in MENU.values())
    stay = ota.athera_stay_ids
    check(
        len(pos_order) == 1
        and pos_order.session_id.state == "closed"
        and same(pos_order.athera_hotel_charge, food * 1.1)
        and pos_order.athera_hotel_payment_id.journal_id.name == QRIS,
        f"POS {pos_order.name} {ROOM_CHARGE} {pos_order.athera_hotel_charge:,.0f}: settled at check-out by {QRIS}",
    )
    invoices = ota.invoice_ids.filtered(lambda m: m.state == "posted")
    check(
        ota.athera_hotel_status == "checked_out"
        and same(ota.athera_balance, 0)
        and same(sum(invoices.mapped("amount_total")), price("ota") * 1.1)
        and all(m.payment_state in ("paid", "in_payment") for m in invoices)
        and food not in invoices.invoice_line_ids.mapped("price_subtotal"),
        f"OTA {ota.name} ({ota.athera_agent_name}, komisi {ota.athera_commission:g} %): room {stay.room_id.name}, "
        f"invoice {sum(invoices.mapped('amount_total')):,.0f} paid by {QRIS}",
    )
    check(
        stay.is_foreign and stay.id_type == "passport" and stay.apoa_reported_date,
        f"  APOA: {stay.guest_id.name} ({stay.nationality_id.name}, paspor) reported",
    )
    attachment = env["ir.attachment"].search([("name", "=like", "tamu-asing-%.xlsx")], order="id desc", limit=1)
    with zipfile.ZipFile(io.BytesIO(attachment.raw)) as book:
        check(PASSPORT in book.read("xl/sharedStrings.xml").decode(), f"  APOA XLSX {attachment.name}")

    corporate = folio(env, company, "corporate")
    invoice = corporate.invoice_ids.filtered(lambda m: m.state == "posted")
    check(
        corporate.athera_city_ledger
        and corporate.athera_hotel_status == "checked_out"
        and invoice.partner_id.name == CORPORATE
        and invoice.payment_state == "not_paid"
        and same(invoice.amount_total, price("corporate") * 1.1),
        f"corporate {corporate.name}: 2 rooms, city ledger invoice {invoice.name} {invoice.amount_total:,.0f} open",
    )
    env["athera.hotel.overview"].action_open()
    overview = env["athera.hotel.overview"].search([("company_id", "=", company.id)])
    figures = overview.overview_figures()[0]
    check(
        same(figures["city_ledger_open"], invoice.amount_total),
        f"  open city ledger {figures['city_ledger_open']:,.0f}",
    )

    no_show = folio(env, company, "no_show")
    fee = ROOM_TYPES["Deluxe (demo)"][0]
    invoice = no_show.invoice_ids.filtered(lambda m: m.state == "posted")
    check(
        no_show.athera_hotel_status == "no_show" and same(invoice.amount_total, fee * 1.1),
        f"no-show {no_show.name}: first-night fee invoiced {invoice.amount_total:,.0f}",
    )

    dirty = rooms.filtered(lambda r: r.hk_status == "dirty")
    check(
        sorted(dirty.mapped("name")) == ["102", "103", "201"] and all(r.activity_ids for r in dirty),
        f"housekeeping: {', '.join(sorted(dirty.mapped('name')))} dirty after check-out, clean task scheduled",
    )
    html = env["ir.actions.report"]._render_qweb_html("athera_hotel.action_report_housekeeping", rooms.ids)[0].decode()
    check("Rooms to Clean" in html or "Kamar" in html, "  housekeeping sheet printed")

    revenue_rooms = price("walk_in") + price("ota") + price("corporate") + fee
    revenue = revenue_rooms + food
    tax = currency.round(revenue * 0.1)
    month = env["athera.fnb.report"].pbjt_monthly(today.year, company.id)["months"][today.month - 1]
    check(
        same(month["base"], revenue) and same(month["tax"], tax),
        f"rekap PBJT {month['label']}: base {month['base']:,.0f} (kamar {revenue_rooms:,} + resto {food:,}), "
        f"tax {month['tax']:,.0f}",
    )
    payable = pbjt.invoice_repartition_line_ids.account_id
    balance = -sum(
        env["account.move.line"]
        .search([("account_id", "in", payable.ids), ("parent_state", "=", "posted"), ("company_id", "=", company.id)])
        .mapped("balance")
    )
    check(same(balance, tax), f"{payable.display_name} balance {balance:,.0f}")

    pph_tax = currency.round(revenue * 0.005)
    pph = env["athera.pph.final"].monthly(today.year, company.id)["months"][today.month - 1]
    check(
        same(pph["turnover"], revenue) and same(pph["tax"], pph_tax),
        f"PPh Final {pph['label']}: omzet {pph['turnover']:,.0f} (PBJT not counted), tax {pph['tax']:,.0f}",
    )
    ref = f"PPh Final UMKM {today.year}-{today.month:02d}"
    entry = env["account.move"].search([("company_id", "=", company.id), ("ref", "=", ref)])
    check(entry.state == "posted" and same(entry.amount_total, pph_tax), f"{ref} entry {entry.name} posted")

    report = env["athera.l10n.id.report"]
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    pl = report.profit_loss(str(today.replace(day=1)), str(month_end), company.id)
    bs = report.balance_sheet(str(month_end), company.id)
    got, net = pl["totals"]["revenue"][0], pl["totals"]["net_profit"][0]
    assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(
        same(got, revenue) and same(net, revenue - pph_tax),
        f"laba rugi {today:%Y-%m}: revenue {got:,.0f} - PPh Final {pph_tax:,.0f} = net {net:,.0f}",
    )
    check(same(assets, liab_equity), f"neraca balanced {assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in (
        "point_of_sale",
        "athera_l10n_id_reports",
        "athera_l10n_id_pph_final",
        "athera_hotel",
        "athera_hotel_pos",
    ):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    today = fields.Date.context_today(env["res.users"])
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True), today)
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        operate(env(su=True), company)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

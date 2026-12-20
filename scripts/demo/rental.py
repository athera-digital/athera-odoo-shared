# Rental demo scenario (erp-product Phase 5 step B5.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/rental.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_rental installed.
# Creates the fictitious PKP company "Sewa Demo Athera" once (existing companies are not touched): a camera and event
# gear rental shop. Products: mirrorless camera by serial (3 units, 350,000 / day, 2,000,000 / week, deposit
# 2,000,000, preparation 12 h), video tripod (6 units, sales price 50,000 / day), LED panel (4 units, 150,000 / day,
# late fee 25,000 / hour or 200,000 / day, deposit 500,000), sound system (2 units, 750,000 / day, deposit 1,000,000,
# preparation 24 h). Deposits go to a liability account. A staff user (Sewa / User) without password. Dated relative to
# now:
# - A 9 days, returned yesterday on time, one camera damaged -> damage fee, camera to *Rusak*, deposit refunded;
# - B 2 LED panels, return was 5 hours ago, still out -> the hourly job flags it late;
# - C sound system returned 1 day 3 hours late -> late fee 2 days, deposit refunded;
# - D 2 cameras (one serial reserved) + 2 tripods, pick-up today, not picked up yet;
# - E quotation overlapping D with a 10 % pricelist: no camera left -> the staff cannot confirm.
# Invoices are posted, never e-mailed. Then checks every step and prints "CHECK ok ..." lines. Run it again to
# re-check only.
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError

COMPANY = "Sewa Demo Athera"
CAMERA, TRIPOD, LED, SOUND = (
    "Kamera Mirrorless (demo)",
    "Tripod Video (demo)",
    "Lampu LED Panel (demo)",
    "Sound System 1000W (demo)",
)
LOTS = ("SDA-CAM-01", "SDA-CAM-02", "SDA-CAM-03")
CUSTOMERS = {
    "A": "PT Produksi Film A (demo)",
    "B": "CV Event B (demo)",
    "C": "Wedding Organizer C (demo)",
    "D": "PT Konser D (demo)",
    "E": "Studio Foto E (demo)",
}
STAFF = ("sewa.staf.demo", "Staf Sewa (demo)")
PRICELIST = "Pelanggan tetap 10% (demo)"
DAMAGE_FEE = 1_500_000


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def product(env, company, name):
    return find(env, "product.template", name, company).product_variant_id


def lot(env, company, name):
    return env["stock.lot"].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Sewa No. 10 (fiktif)",
            "city": "Yogyakarta",
            "phone": "0274000010",
            "vat": "0000000000000010",  # fictitious NPWP (16 digits)
            "tz": "Asia/Jakarta",
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    # CE 20 creates no warehouse for a company made in odoo shell.
    wh = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1) or env["stock.warehouse"].create(
        {"name": "Gudang Sewa (demo)", "code": "SEWA", "company_id": company.id}
    )
    deposit_account = env["account.account"].create(
        {
            "code": "21990010",
            "name": "Uang Jaminan Sewa (demo)",
            "account_type": "liability_current",
            "company_ids": [Command.set(company.ids)],
        }
    )
    company.write({"athera_rental_deposit_account_id": deposit_account.id, "athera_rental_grace_hours": 1})
    env["res.users"].with_context(no_reset_password=True).create(
        {
            "login": STAFF[0],
            "name": STAFF[1],
            "company_id": company.id,
            "company_ids": [Command.set(company.ids)],
            "group_ids": [Command.set([env.ref("base.group_user").id, env.ref("athera_rental.group_user").id])],
        }
    )
    for index, name in enumerate(CUSTOMERS.values(), start=1):
        env["res.partner"].create(
            {
                "name": name,
                "company_id": company.id,
                "is_company": True,
                "country_id": env.ref("base.id").id,
                "phone": f"0812 0000 00{index:02d}",
            }
        )
    env["product.pricelist"].create(
        {
            "name": PRICELIST,
            "company_id": company.id,
            "currency_id": idr.id,
            "item_ids": [Command.create({"compute_price": "discount", "price_discount": 10, "applied_on": "3_global"})],
        }
    )
    taxes = [Command.set(company.account_sale_tax_id.ids)]
    goods = {"company_id": company.id, "type": "consu", "is_storable": True, "athera_rent_ok": True, "taxes_id": taxes}
    Product = env["product.template"]
    Product.create(
        [
            {
                **goods,
                "name": CAMERA,
                "tracking": "serial",
                "athera_preparation_hours": 12,
                "athera_deposit": 2_000_000,
                "athera_rental_price_ids": [
                    Command.create({"duration": 1, "unit": "day", "price": 350_000, "currency_id": idr.id}),
                    Command.create({"duration": 1, "unit": "week", "price": 2_000_000, "currency_id": idr.id}),
                ],
            },
            {**goods, "name": TRIPOD, "list_price": 50_000},
            {
                **goods,
                "name": LED,
                "athera_late_fee_hour": 25_000,
                "athera_late_fee_day": 200_000,
                "athera_deposit": 500_000,
                "athera_rental_price_ids": [
                    Command.create({"duration": 1, "unit": "day", "price": 150_000, "currency_id": idr.id})
                ],
            },
            {
                **goods,
                "name": SOUND,
                "athera_preparation_hours": 24,
                "athera_deposit": 1_000_000,
                "athera_rental_price_ids": [
                    Command.create({"duration": 1, "unit": "day", "price": 750_000, "currency_id": idr.id})
                ],
            },
        ]
    )
    camera = product(env, company, CAMERA)
    Quant = env["stock.quant"].with_context(inventory_mode=True)
    for name in LOTS:
        serial = env["stock.lot"].create({"name": name, "product_id": camera.id, "company_id": company.id})
        Quant.create(
            {"product_id": camera.id, "location_id": wh.lot_stock_id.id, "lot_id": serial.id, "inventory_quantity": 1}
        ).action_apply_inventory()
    for name, qty in ((TRIPOD, 6), (LED, 4), (SOUND, 2)):
        Quant.create(
            {"product_id": product(env, company, name).id, "location_id": wh.lot_stock_id.id, "inventory_quantity": qty}
        ).action_apply_inventory()
    return company


def rental(env, company, key, start, end, lines, **extra):
    return env["sale.order"].create(
        {
            **extra,
            "partner_id": find(env, "res.partner", CUSTOMERS[key], company).id,
            "company_id": company.id,
            "athera_is_rental": True,
            "athera_pickup_date": start,
            "athera_return_date": end,
            "client_order_ref": f"Sewa {key} (demo)",
            "order_line": [
                Command.create({"product_id": product(env, company, name).id, "product_uom_qty": qty})
                for name, qty in lines
            ],
        }
    )


def wizard(order, mode, done_at):
    action = order.action_athera_pickup() if mode == "pickup" else order.action_athera_return()
    wiz = order.env["athera.rental.wizard"].browse(action["res_id"])
    wiz.done_at = done_at
    return wiz


def wizard_line(wiz, env, company, name):
    return wiz.line_ids.filtered(lambda line: line.product_id == product(env, company, name))


def invoice(order):
    move = order._create_invoices()
    move.action_post()
    return move


def scenario(env, company, now):
    camera_lots = [lot(env, company, name) for name in LOTS]
    a = rental(env, company, "A", now - timedelta(days=10), now - timedelta(days=1), [(CAMERA, 2), (TRIPOD, 2)])
    a.action_confirm()
    invoice(a)
    pick = wizard(a, "pickup", a.athera_pickup_date)
    wizard_line(pick, env, company, CAMERA).lot_ids = camera_lots[0] | camera_lots[1]
    pick.action_validate()
    back = wizard(a, "return", a.athera_return_date)
    wizard_line(back, env, company, CAMERA).write(
        {
            "lot_ids": [Command.set((camera_lots[0] | camera_lots[1]).ids)],
            "qty_damaged": 1,
            "damaged_lot_ids": [Command.set(camera_lots[1].ids)],
            "damage_fee": DAMAGE_FEE,
            "damage_note": "Lensa tergores",
        }
    )
    back.action_validate()
    invoice(a)

    b = rental(env, company, "B", now - timedelta(days=3), now - timedelta(hours=5), [(LED, 2)])
    b.action_confirm()
    invoice(b)
    wizard(b, "pickup", b.athera_pickup_date).action_validate()

    c = rental(env, company, "C", now - timedelta(days=4), now - timedelta(days=2), [(SOUND, 1)])
    c.action_confirm()
    invoice(c)
    wizard(c, "pickup", c.athera_pickup_date).action_validate()
    wizard(c, "return", c.athera_return_date + timedelta(days=1, hours=3)).action_validate()
    invoice(c)

    d = rental(env, company, "D", now, now + timedelta(days=3), [(CAMERA, 2), (TRIPOD, 2)])
    d.order_line.filtered(lambda line: line.product_id.tracking == "serial").athera_lot_ids = camera_lots[0]
    d.action_confirm()

    rental(
        env,
        company,
        "E",
        now + timedelta(days=1),
        now + timedelta(days=3),
        [(CAMERA, 1), (LED, 1)],
        pricelist_id=find(env, "product.pricelist", PRICELIST, company).id,
    )
    env["sale.order"]._cron_athera_rental()


def verify(env, company, now):
    orders = {
        key: env["sale.order"].search(
            [("client_order_ref", "=", f"Sewa {key} (demo)"), ("company_id", "=", company.id)], limit=1
        )
        for key in CUSTOMERS
    }
    a, b, c, d, e = (orders[key] for key in "ABCDE")
    camera, tripod, led, sound = (product(env, company, name) for name in (CAMERA, TRIPOD, LED, SOUND))
    rented, damaged = company._athera_rental_locations()
    stock = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1).lot_stock_id

    def kind(order, value):
        return order.order_line.filtered(lambda line: line.athera_rental_kind == value)

    cam_a = a.order_line.filtered(lambda line: line.product_id == camera)
    check(
        cam_a.price_unit == 2_700_000 and cam_a.athera_price_breakdown,
        f"A: camera 9 days = {cam_a.price_unit:,.0f} ({cam_a.athera_price_breakdown})",
    )
    tripod_a = a.order_line.filtered(lambda line: line.product_id == tripod)
    check(tripod_a.price_unit == 450_000, f"A: tripod 9 days at the sales price per day = {tripod_a.price_unit:,.0f}")
    check(
        cam_a.tax_ids == company.account_sale_tax_id and not kind(a, "deposit").tax_ids,
        f"A: PPN from the product ({cam_a.tax_ids.name}), deposit line without tax",
    )
    deposit = kind(a, "deposit")
    deposit_aml = a.invoice_ids.invoice_line_ids.filtered(lambda aml: aml.sale_line_ids == deposit)
    check(
        deposit.price_subtotal == 4_000_000 and deposit_aml.account_id == company.athera_rental_deposit_account_id,
        f"A: deposit {deposit.price_subtotal:,.0f} invoiced on {deposit_aml.account_id.display_name}",
    )
    check(
        not (a | b | c | d).picking_ids,
        "confirm makes no delivery: rented items never leave the company",
    )
    check(
        a.athera_rental_status == "returned" and a.athera_picking_count == 3,
        f"A: returned, transfers {', '.join(a.athera_picking_ids.mapped('name'))}",
    )
    damaged_quant = env["stock.quant"].search([("lot_id.name", "=", LOTS[1]), ("quantity", ">", 0)])
    good_quant = env["stock.quant"].search([("lot_id.name", "=", LOTS[0]), ("quantity", ">", 0)])
    check(
        damaged_quant.location_id == damaged and good_quant.location_id == stock,
        f"A: {LOTS[1]} in {damaged.display_name}, {LOTS[0]} back in {stock.display_name}",
    )
    fee = kind(a, "damage")
    check(
        fee.price_unit == DAMAGE_FEE and fee.qty_invoiced == 1,
        f"A: damage fee {fee.price_unit:,.0f} invoiced ('{fee.name}')",
    )
    refund = a.athera_deposit_refund_id
    check(
        refund.move_type == "out_refund" and refund.state == "posted" and refund.amount_total == 4_000_000,
        f"A: deposit refunded by credit note {refund.name} {refund.amount_total:,.0f}",
    )
    check(not kind(a, "late"), "A: returned on time, no late fee")

    check(
        b.athera_rental_status == "late" and b.activity_ids,
        f"B: return was {b.athera_return_date} UTC, flagged late by the job, activity for the salesperson",
    )
    b_quant = env["stock.quant"].search([("product_id", "=", led.id), ("location_id", "=", rented.id)])
    check(b_quant.quantity == 2, f"B: 2 LED panels in {rented.display_name}")
    check(
        led.with_context(warehouse_id=False).qty_available == 4,
        "B: rented panels stay company stock (on hand 4, internal location)",
    )
    url = b.action_athera_whatsapp()["url"]
    check(url.startswith("https://wa.me/62812000000"), "B: WhatsApp reminder link")

    late = kind(c, "late")
    check(
        late.price_unit == 1_500_000 and late.qty_invoiced == 1,
        f"C: 1 day 3 h late - 1 h grace = 2 days x 750,000 = {late.price_unit:,.0f} invoiced ('{late.name}')",
    )
    check(
        c.athera_rental_status == "returned" and c.athera_deposit_refund_id.amount_total == 1_000_000,
        f"C: returned, deposit {c.athera_deposit_refund_id.amount_total:,.0f} refunded",
    )

    cam_d = d.order_line.filtered(lambda line: line.product_id == camera)
    check(
        d.athera_rental_status == "booked" and cam_d.athera_lot_ids.name == LOTS[0] and cam_d.price_unit == 1_050_000,
        f"D: booked, {LOTS[0]} reserved, camera 3 days {cam_d.price_unit:,.0f}",
    )
    cam_e = e.order_line.filtered(lambda line: line.product_id == camera)
    led_e = e.order_line.filtered(lambda line: line.product_id == led)
    check(
        cam_e.athera_available_qty == 0 and cam_e.athera_availability_warning,
        f"E: no camera free (one damaged, two on D), warning '{cam_e.athera_availability_warning}'",
    )
    check(led_e.price_unit == 270_000, f"E: LED 2 days with {PRICELIST} = {led_e.price_unit:,.0f}")
    staff = env["res.users"].search([("login", "=", STAFF[0])])
    try:
        with env.cr.savepoint():
            e.with_user(staff).action_confirm()
        refused = False
    except UserError:
        refused = True
    check(refused and e.state == "draft", "E: the staff cannot confirm a short rental")
    check(
        sound.with_context(warehouse_id=False).qty_available == 2,
        "C: sound system back in stock (2 on hand)",
    )

    env.flush_all()
    rows = env["athera.rental.schedule"].search([("order_id", "in", (a | b | c | d).ids)])
    b_rows = rows.filtered(lambda row: row.order_id == b)
    check(
        set(rows.order_id.ids) == set((a | b | c | d).ids) and set(b_rows.mapped("status")) == {"late"},
        f"schedule: {len(rows)} rows, B late",
    )
    for xmlid in ("athera_rental.action_report_rental_pickup", "athera_rental.action_report_rental_return"):
        html, _type = env["ir.actions.report"]._render_qweb_html(xmlid, a.ids)
        check(a.name in html.decode(), f"report {xmlid.split('.')[1]} renders for {a.name}")
    env["athera.rental.overview"].action_open()
    [figures] = env["athera.rental.overview"].search([("company_id", "=", company.id)]).overview_figures()
    ran_today = fields.Date.context_today(company, company.create_date) == fields.Date.context_today(company)
    check(
        figures["active_count"] == 2
        and figures["pickup_today"] == (1 if ran_today else 0)  # D is picked up on the day the scenario ran
        and figures["late_count"] == 1
        and figures["deposit_held"] == 1_000_000
        and figures["utilisation_month"] > 0
        and figures["revenue_month"] > 0,
        f"overview: active {figures['active_count']}, pick-ups today {figures['pickup_today']},"
        f" returns today {figures['return_today']}, late {figures['late_count']},"
        f" utilisation {figures['utilisation_month']:.1f} %, revenue {figures['revenue_month']:,.0f},"
        f" deposits held {figures['deposit_held']:,.0f}",
    )
    partner = a.partner_id
    check(partner.athera_rental_count == 1, f"customer A smart button: {partner.athera_rental_count}")
    for model, types in (
        ("sale.order", ("list", "form", "kanban", "pivot", "graph", "search")),
        ("athera.rental.schedule", ("calendar", "list", "form", "pivot", "graph", "search")),
        ("athera.rental.wizard", ("form",)),
    ):
        for view_type in types:
            env[model].with_user(staff).get_view(view_type=view_type)
        check(True, f"{model}: views {', '.join(types)} load for the staff")
    env["athera.rental.overview"].get_view(view_type="kanban")
    check(True, "athera.rental.overview: kanban loads (managers only)")

    report = env["athera.l10n.id.report"]
    bs = report.balance_sheet(str(fields.Date.context_today(env["res.users"])), company.id)
    total_assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(company.currency_id.compare_amounts(total_assets, liab_equity) == 0, f"neraca balanced {total_assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin, context=dict(env.context, tz="Asia/Jakarta"))
    for name in ("l10n_id", "athera_l10n_id_reports", "athera_rental"):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    now = fields.Datetime.now().replace(minute=0, second=0, microsecond=0)
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True))
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        scenario(env, company, now)
    verify(env, company, now)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

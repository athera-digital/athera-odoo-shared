# Vehicle rental demo scenario (erp-product Phase 6 step R.3, docs/PHASE6.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/rental_vehicle.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_l10n_id_pph_final, athera_rental_fleet, athera_rental_recurring
# installed (the glues auto-install with athera_rental + fleet / athera_sale_recurring).
# Creates the fictitious non-PKP company "Rental Mobil Demo Athera" (PPh Final 0.5 %, no PPN) once (existing
# companies are not touched): a car and motorbike rental in Yogyakarta. Fleet: 2 Avanza + 2 Innova + 2 Beat, each
# vehicle linked to a rental serial (its plate), STNK valid 2 years, insurance on the cars (Innova AB 1003 DA
# expires in 20 days). Two drivers, a staff user (Sewa / User) without password, plan "Kontrak 12 bulan (demo)".
# Dated relative to now:
# - A daily lepas kunci Avanza 3 days, back yesterday on time: 800 km driven (600 included), fuel 8/8 -> 5/8
#   -> extra km + fuel fees, deposit refunded;
# - B Innova with driver, 07:00 three days ago to 21:00 the day after: driver fee 2 days, overtime 2 h;
# - C 12-month corporate contract on Avanza AB 1002 DA since a month ago: the recurring engine issued 2 monthly
#   invoices (deposit on the first), the car is out for the whole term;
# - Innova AB 1004 DA in the workshop (running service) -> not available;
# - F Beat 2 days, returned 4 h late -> late fee (1 h grace);
# - G Beat out now, back tomorrow (deposit held);
# - E quotation for 2 Innova tomorrow: one in service -> only 1 free, the staff cannot confirm.
# Month-end PPh Final per invoiced month. Invoices are posted, never e-mailed. Then checks every step and prints
# "CHECK ok ..." lines. Run it again to re-check only.
import calendar
from datetime import datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import UserError

COMPANY = "Rental Mobil Demo Athera"
TZ = "Asia/Jakarta"
AVANZA, INNOVA, BEAT = "Toyota Avanza (demo)", "Toyota Innova (demo)", "Honda Beat (demo)"
# product: day price, km per day, extra km price, fuel fee per 1/8, deposit, late fee per hour, late fee per day
PRODUCTS = {
    AVANZA: (350_000, 200, 2_000, 40_000, 1_000_000, 50_000, 350_000),
    INNOVA: (600_000, 250, 3_000, 60_000, 2_000_000, 75_000, 600_000),
    BEAT: (75_000, 0, 0, 10_000, 300_000, 15_000, 75_000),
}
CONTRACT_PRICE = 7_500_000  # Avanza per month on the 12-month plan
# plate: product, brand, model, vehicle type, odometer
VEHICLES = {
    "AB 1001 DA": (AVANZA, "Toyota", "Avanza", "car", 25_000),
    "AB 1002 DA": (AVANZA, "Toyota", "Avanza", "car", 18_000),
    "AB 1003 DA": (INNOVA, "Toyota", "Innova", "car", 40_000),
    "AB 1004 DA": (INNOVA, "Toyota", "Innova", "car", 39_500),
    "AB 2001 DB": (BEAT, "Honda", "Beat", "bike", 8_000),
    "AB 2002 DB": (BEAT, "Honda", "Beat", "bike", 6_000),
}
IN_SERVICE = "AB 1004 DA"
INSURANCE_SOON = "AB 1003 DA"  # insurance expires 20 days after the demo was created
CUSTOMERS = {
    "A": "Bapak Andi Pratama (demo)",
    "B": "Keluarga Wisata B (demo)",
    "C": "PT Korporat Contoh C (demo)",
    "E": "CV Tour E (demo)",
    "F": "Mahasiswa F (demo)",
    "G": "Ibu Gita G (demo)",
}
DRIVERS = ("Pak Joko (demo)", "Pak Slamet (demo)")
STAFF = ("rental.mobil.staf.demo", "Staf Rental Mobil (demo)")
PLAN = "Kontrak 12 bulan (demo)"
A_KM, A_FUEL = 800, "5"
B_KM = 450


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def product(env, company, name):
    return find(env, "product.template", name, company).product_variant_id


def lot(env, company, plate):
    return env["stock.lot"].search([("name", "=", plate), ("company_id", "=", company.id)], limit=1)


def local(day, hour):
    """`day` at `hour` in Jakarta as a naive UTC datetime."""
    zone = pytz.timezone(TZ)
    return zone.localize(datetime.combine(day, time(hour))).astimezone(pytz.utc).replace(tzinfo=None)


def setup(env, today):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Wisata No. 19 (fiktif)",
            "city": "Yogyakarta",
            "phone": "0274000019",
            "vat": "0000000000000019",  # fictitious NPWP (16 digits)
            "tz": TZ,
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    # Non-PKP: no PPN. Loading the chart gives the company's default sales tax to every shared product, the rental
    # fee products (driver, overtime, late fee...) too: take this company's taxes off them.
    company_taxes = env["account.tax"].with_context(active_test=False).search([("company_id", "=", company.id)])
    shared = (
        env["product.template"]
        .with_context(active_test=False)
        .search([("company_id", "=", False), ("taxes_id", "in", company_taxes.ids)])
    )
    shared.write({"taxes_id": [Command.unlink(tax.id) for tax in company_taxes]})
    company.account_sale_tax_id = False
    # CE 20 creates no warehouse for a company made in odoo shell.
    if not env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1):
        env["stock.warehouse"].create({"name": "Pool Rental (demo)", "code": "RMDA", "company_id": company.id})
    accounts = env["account.account"].with_company(company)
    deposit = accounts.create(
        {"code": "21990019", "name": "Uang Jaminan Sewa (demo)", "account_type": "liability_current"}
    )
    tax_expense = accounts.create({"code": "69990019", "name": "Beban PPh Final (demo)", "account_type": "expense"})
    tax_payable = accounts.create(
        {"code": "21990020", "name": "Utang PPh Final (demo)", "account_type": "liability_current"}
    )
    misc = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)
    company.write(
        {
            "athera_rental_deposit_account_id": deposit.id,
            "athera_rental_grace_hours": 1,
            "athera_driver_hours": 12,
            "athera_pph_final_type": "pt_perorangan",
            "athera_pph_final_start_year": today.year,
            "athera_pph_final_journal_id": misc.id,
            "athera_pph_final_expense_account_id": tax_expense.id,
            "athera_pph_final_payable_account_id": tax_payable.id,
        }
    )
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
                "is_company": name.startswith(("PT", "CV")),
                "country_id": env.ref("base.id").id,
                "phone": f"0813 0000 00{index:02d}",
            }
        )
    tag = env.ref("athera_rental_fleet.employee_category_driver")
    env["hr.employee"].create(
        [{"name": name, "company_id": company.id, "category_ids": [Command.set(tag.ids)]} for name in DRIVERS]
    )
    plan = env["athera.recurring.plan"].create(
        {
            "name": PLAN,
            "interval": 1,
            "unit": "month",
            "min_periods": 12,
            "invoice_mode": "post",
            "renewal": "manual",
            "company_id": company.id,
        }
    )
    for name, (price, km, km_price, fuel, deposit_amount, late_hour, late_day) in PRODUCTS.items():
        values = {
            "name": name,
            "company_id": company.id,
            "type": "consu",
            "is_storable": True,
            "tracking": "serial",
            "athera_rent_ok": True,
            "taxes_id": [Command.clear()],  # non-PKP: no PPN
            "athera_km_per_day": km,
            "athera_extra_km_price": km_price,
            "athera_fuel_fee": fuel,
            "athera_deposit": deposit_amount,
            "athera_late_fee_hour": late_hour,
            "athera_late_fee_day": late_day,
            "athera_rental_price_ids": [
                Command.create({"duration": 1, "unit": "day", "price": price, "currency_id": idr.id})
            ],
        }
        if name == AVANZA:
            values.update(
                {
                    "athera_recurring": True,
                    "athera_recurring_price_ids": [Command.create({"plan_id": plan.id, "price": CONTRACT_PRICE})],
                }
            )
        env["product.template"].create(values)

    stnk = env.ref("athera_rental_fleet.service_type_stnk")
    insurance = env.ref("athera_rental_fleet.service_type_insurance")
    Brand, Model = env["fleet.vehicle.model.brand"], env["fleet.vehicle.model"]
    for plate, (name, brand_name, model_name, vehicle_type, km) in VEHICLES.items():
        brand = Brand.search([("name", "=", brand_name)], limit=1) or Brand.create({"name": brand_name})
        model = Model.search([("name", "=", model_name), ("brand_id", "=", brand.id)], limit=1) or Model.create(
            {"name": model_name, "brand_id": brand.id, "vehicle_type": vehicle_type}
        )
        vehicle = env["fleet.vehicle"].create({"model_id": model.id, "license_plate": plate, "company_id": company.id})
        env["athera.rental.fleet.unit.wizard"].with_context(default_vehicle_id=vehicle.id).create(
            {"product_id": product(env, company, name).id}
        ).action_create()
        env["fleet.vehicle.odometer"].create(
            {"vehicle_id": vehicle.id, "value": km, "date": today - timedelta(days=40)}
        )
        Contract = env["fleet.vehicle.log.contract"]
        Contract.create(
            {
                "vehicle_id": vehicle.id,
                "cost_subtype_id": stnk.id,
                "start_date": today - timedelta(days=60),
                "expiration_date": today + relativedelta(years=2),
            }
        )
        if vehicle_type == "car":
            Contract.create(
                {
                    "vehicle_id": vehicle.id,
                    "cost_subtype_id": insurance.id,
                    "start_date": today - timedelta(days=60),
                    "expiration_date": today
                    + (timedelta(days=20) if plate == INSURANCE_SOON else relativedelta(years=1)),
                }
            )
    return company


def rental(env, company, key, start, end, lines, **extra):
    """`lines`: (product name, plates or quantity)."""
    commands = []
    for name, units in lines:
        values = {"product_id": product(env, company, name).id}
        if isinstance(units, int):
            values["product_uom_qty"] = units
        else:
            serials = env["stock.lot"].browse([lot(env, company, plate).id for plate in units])
            values.update({"product_uom_qty": len(serials), "athera_lot_ids": [Command.set(serials.ids)]})
        commands.append(Command.create(values))
    values = {
        "partner_id": find(env, "res.partner", CUSTOMERS[key], company).id,
        "company_id": company.id,
        "athera_is_rental": True,
        "client_order_ref": f"Sewa {key} (demo)",
        "order_line": commands,
        **extra,
    }
    if start:
        values.update({"athera_pickup_date": start, "athera_return_date": end})
    return env["sale.order"].create(values)


def move(order, mode, done_at, odometer=None, fuel="8"):
    """Pick-up or return wizard: every reserved serial, odometer (km added to the last reading) and fuel."""
    action = order.action_athera_pickup() if mode == "pickup" else order.action_athera_return()
    wiz = order.env["athera.rental.wizard"].browse(action["res_id"])
    wiz.done_at = done_at
    for line in wiz.line_ids:
        line.lot_ids = line.sale_line_id.athera_lot_ids
    for vline in wiz.vehicle_line_ids:
        vline.write({"odometer": vline.odometer + (odometer or 0), "fuel": fuel})
    wiz.action_validate()


def invoice(order):
    move_ = order._create_invoices()
    move_.action_post()
    return move_


def scenario(env, company, now):
    today = fields.Date.context_today(company, now)
    env["fleet.vehicle.log.services"].create(
        {
            "vehicle_id": lot(env, company, IN_SERVICE).athera_vehicle_id.id,
            "service_type_id": env["fleet.service.type"]
            .create({"name": "Servis berkala (demo)", "category": "service"})
            .id,
            "description": "Servis berkala 40.000 km (demo)",
            "date_from": today,
            "state": "running",
        }
    )

    c = rental(
        env,
        company,
        "C",
        None,
        None,
        [(AVANZA, ["AB 1002 DA"])],
        athera_plan_id=find(env, "athera.recurring.plan", PLAN, company).id,
        athera_start_date=today - relativedelta(months=1),
    )
    c.action_confirm()  # the recurring engine catches up the periods started so far
    move(c, "pickup", c.athera_pickup_date)

    a = rental(env, company, "A", now - timedelta(days=4), now - timedelta(days=1), [(AVANZA, ["AB 1001 DA"])])
    a.action_confirm()
    invoice(a)
    move(a, "pickup", a.athera_pickup_date)
    move(a, "return", a.athera_return_date, odometer=A_KM, fuel=A_FUEL)
    invoice(a)

    b = rental(
        env,
        company,
        "B",
        local(today - timedelta(days=3), 7),
        local(today - timedelta(days=2), 21),
        [(INNOVA, ["AB 1003 DA"])],
        athera_with_driver=True,
        athera_driver_ids=[Command.set(find(env, "hr.employee", DRIVERS[0], company).ids)],
    )
    b.action_confirm()
    invoice(b)
    move(b, "pickup", b.athera_pickup_date)
    move(b, "return", b.athera_return_date, odometer=B_KM)
    invoice(b)

    f = rental(env, company, "F", now - timedelta(days=3), now - timedelta(days=1), [(BEAT, ["AB 2001 DB"])])
    f.action_confirm()
    invoice(f)
    move(f, "pickup", f.athera_pickup_date)
    move(f, "return", f.athera_return_date + timedelta(hours=4), odometer=120)
    invoice(f)

    g = rental(env, company, "G", now - timedelta(days=1), now + timedelta(days=1), [(BEAT, ["AB 2002 DB"])])
    g.action_confirm()
    invoice(g)
    move(g, "pickup", g.athera_pickup_date)

    rental(env, company, "E", now + timedelta(days=1), now + timedelta(days=3), [(INNOVA, 2)])
    env["sale.order"]._cron_athera_rental()

    if "athera.deferral.line" in env:
        # athera_account_deferred (installed on demo_prod) spreads the prepaid contract invoices over their period:
        # recognise what is due now, as its daily job does.
        env["athera.deferral.line"].search(
            [
                ("deferral_id.company_id", "=", company.id),
                ("posted", "=", False),
                ("date", "<=", today),
                ("state", "=", "running"),
            ]
        )._post()
    months = sorted({(d.year, d.month) for d in invoices(env, company).mapped("invoice_date")})
    for year, month in months:
        if env["athera.pph.final"].monthly(year, company.id)["months"][month - 1]["tax"]:
            entry = env["athera.pph.final"].create_draft_entry(year, month, company.id)
            env["account.move"].browse(entry).action_post()


def invoices(env, company):
    return env["account.move"].search(
        [("company_id", "=", company.id), ("move_type", "=", "out_invoice"), ("state", "=", "posted")]
    )


def verify(env, company):
    currency = company.currency_id

    def same(x, y):
        return currency.compare_amounts(x, y) == 0

    orders = {
        key: env["sale.order"].search(
            [("client_order_ref", "=", f"Sewa {key} (demo)"), ("company_id", "=", company.id)], limit=1
        )
        for key in CUSTOMERS
    }
    a, b, c, e, f, g = (orders[key] for key in "ABCEFG")
    vehicles = env["fleet.vehicle"].search([("company_id", "=", company.id)])

    def kind(order, value):
        return order.order_line.filtered(lambda line: line.athera_rental_kind == value)

    def vehicle(plate):
        return lot(env, company, plate).athera_vehicle_id

    check(
        len(vehicles) == 6 and vehicles.athera_lot_id.mapped("name") == vehicles.mapped("license_plate"),
        f"{len(vehicles)} vehicles, each linked to the rental serial of its plate",
    )
    statuses = {plate: vehicle(plate).athera_rental_status for plate in VEHICLES}
    check(
        statuses
        == {
            "AB 1001 DA": "available",
            "AB 1002 DA": "rented",
            "AB 1003 DA": "available",
            "AB 1004 DA": "service",
            "AB 2001 DB": "available",
            "AB 2002 DB": "rented",
        },
        f"vehicle statuses {statuses}",
    )

    price, km_day, km_price, fuel_fee, deposit, _late_hour, _late_day = PRODUCTS[AVANZA]
    car_a = a.order_line.filtered("athera_is_rental")
    check(car_a.price_subtotal == 3 * price, f"A: Avanza 3 days = {car_a.price_subtotal:,.0f}")
    km = kind(a, "km")
    extra_km = A_KM - 3 * km_day
    check(
        km.product_uom_qty == extra_km and same(km.price_subtotal, extra_km * km_price),
        f"A: {A_KM} km driven, {3 * km_day} included -> {extra_km:.0f} km x {km_price:,} = {km.price_subtotal:,.0f}",
    )
    fuel = kind(a, "fuel")
    check(
        same(fuel.price_subtotal, (8 - int(A_FUEL)) * fuel_fee),
        f"A: fuel 8/8 -> {A_FUEL}/8 = {fuel.price_subtotal:,.0f}",
    )
    logs = a._athera_vehicle_logs("return")
    check(
        logs.athera_km_driven == A_KM and vehicle("AB 1001 DA").odometer == VEHICLES["AB 1001 DA"][4] + A_KM,
        f"A: odometer logged on return {logs.value:,.0f} km ({logs.athera_km_driven:.0f} km driven)",
    )
    check(
        a.athera_rental_status == "returned" and same(a.athera_deposit_refund_id.amount_total, deposit),
        f"A: returned on time, deposit {a.athera_deposit_refund_id.amount_total:,.0f} refunded, no late fee",
    )
    check(
        not kind(a, "late") and km.qty_invoiced == km.product_uom_qty and fuel.qty_invoiced == fuel.product_uom_qty,
        "A: extra km and fuel fees invoiced",
    )

    innova_price, innova_km = PRODUCTS[INNOVA][0], PRODUCTS[INNOVA][1]
    car_b = b.order_line.filtered("athera_is_rental")
    driver = kind(b, "driver")
    overtime = kind(b, "overtime")
    check(car_b.price_subtotal == 2 * innova_price, f"B: Innova 07:00 -> 21:00 next day = {car_b.price_subtotal:,.0f}")
    check(
        driver.product_uom_qty == 2 and same(driver.price_subtotal, 500_000) and b.athera_driver_ids.name == DRIVERS[0],
        f"B: driver {b.athera_driver_ids.name} 2 days = {driver.price_subtotal:,.0f}",
    )
    check(
        overtime.product_uom_qty == 2 and same(overtime.price_subtotal, 60_000),
        f"B: 38 h - 24 h - 12 h = 2 h overtime = {overtime.price_subtotal:,.0f}",
    )
    check(not kind(b, "km"), f"B: {B_KM} km within {2 * innova_km} included, no extra km fee")

    contract = c.invoice_ids.filtered(lambda move_: move_.state == "posted").sorted("invoice_date")
    first_deposit = contract[:1].invoice_line_ids.filtered(
        lambda aml: aml.account_id == company.athera_rental_deposit_account_id
    )
    check(
        c.athera_rental_contract
        and c.athera_rental_status == "picked"
        and c.athera_end_date == c.athera_start_date + relativedelta(years=1) - timedelta(days=1),
        f"C: contract {c.athera_duration_label}, Avanza AB 1002 DA out on rent",
    )
    check(
        len(contract) == 2
        and same(contract[0].amount_total, CONTRACT_PRICE + deposit)
        and same(contract[1].amount_total, CONTRACT_PRICE)
        and same(first_deposit.price_subtotal, deposit),
        f"C: 2 monthly invoices by the recurring engine {', '.join(contract.mapped('name'))}"
        f" ({contract[0].amount_total:,.0f} with deposit, {contract[1].amount_total:,.0f})",
    )
    probe_start = local(c.athera_start_date + relativedelta(months=6), 8)
    probe = rental(
        env,
        company,
        "A",
        probe_start,
        probe_start + timedelta(days=2),
        [(AVANZA, ["AB 1002 DA"])],
        client_order_ref="Probe (demo)",
    )
    try:
        with env.cr.savepoint():
            probe.action_confirm()
        blocked = False
    except UserError:
        blocked = True
    probe.unlink()
    check(blocked, "C: AB 1002 DA cannot be rented to anyone else during the contract term")

    beat_price, _km, _kp, _fuel, beat_deposit, beat_late, _ld = PRODUCTS[BEAT]
    late = kind(f, "late")
    check(
        same(late.price_subtotal, 3 * beat_late) and late.qty_invoiced == 1,
        f"F: 4 h late - 1 h grace = 3 h x {beat_late:,} = {late.price_subtotal:,.0f} invoiced",
    )
    check(same(f.athera_deposit_refund_id.amount_total, beat_deposit), "F: deposit refunded")
    check(
        g.athera_rental_status in ("picked", "late") and not g.athera_deposit_refund_id,
        f"G: Beat AB 2002 DB out ({g.athera_rental_status}), deposit held",
    )

    line_e = e.order_line.filtered("athera_is_rental")
    check(
        line_e.athera_available_qty == 1 and "in service" in (line_e.athera_fleet_warning or ""),
        f"E: 2 Innova wanted, 1 free ('{line_e.athera_fleet_warning}')",
    )
    staff = env["res.users"].search([("login", "=", STAFF[0])])
    try:
        with env.cr.savepoint():
            e.with_user(staff).action_confirm()
        refused = False
    except UserError:
        refused = True
    check(refused and e.state == "draft", "E: the staff cannot confirm a short rental")

    check(
        all(not move_.amount_tax for move_ in invoices(env, company)),
        "non-PKP: no PPN on any invoice",
    )
    env["athera.rental.overview"].action_open()
    [figures] = env["athera.rental.overview"].search([("company_id", "=", company.id)]).overview_figures()
    check(
        (figures["vehicles_available"], figures["vehicles_rented"], figures["vehicles_service"]) == (3, 2, 1)
        and figures["documents_expiring"] == 1
        and same(figures["deposit_held"], deposit + beat_deposit),
        f"overview: vehicles available {figures['vehicles_available']}, out {figures['vehicles_rented']},"
        f" in service {figures['vehicles_service']}, documents expiring {figures['documents_expiring']},"
        f" deposits held {figures['deposit_held']:,.0f}",
    )
    for xmlid in ("athera_rental.action_report_rental_pickup", "athera_rental.action_report_rental_return"):
        html, _type = env["ir.actions.report"]._render_qweb_html(xmlid, a.ids)
        check("AB 1001 DA" in html.decode(), f"report {xmlid.split('.')[1]} shows the plate for {a.name}")
    for model, types in (
        ("fleet.vehicle", ("form", "list", "kanban", "search")),
        ("sale.order", ("form", "list", "calendar", "search")),
        ("athera.rental.wizard", ("form",)),
    ):
        for view_type in types:
            env[model].with_user(staff).get_view(view_type=view_type)
        check(True, f"{model}: views {', '.join(types)} load for the staff")

    revenue = (
        3 * price
        + extra_km * km_price
        + (8 - int(A_FUEL)) * fuel_fee
        + 2 * innova_price
        + 500_000
        + 60_000
        + 2 * CONTRACT_PRICE
        + 2 * beat_price
        + 3 * beat_late
        + 2 * beat_price
    )
    # With athera_account_deferred the contract revenue is recognised month by month: P&L + still deferred.
    deferred = 0
    if "athera.deferral" in env:
        deferrals = env["athera.deferral"].search([("company_id", "=", company.id), ("kind", "=", "revenue")])
        deferred = sum(deferrals.mapped("remaining_amount"))
    entries = env["account.move"].search(
        [("company_id", "=", company.id), ("ref", "=like", "PPh Final UMKM %"), ("state", "=", "posted")]
    )
    check(entries, f"PPh Final entries posted: {', '.join(entries.mapped('ref'))}")
    for entry in entries:
        year, month = entry.date.year, entry.date.month
        row = env["athera.pph.final"].monthly(year, company.id)["months"][month - 1]
        check(
            same(row["tax"], currency.round(row["turnover"] * 0.005)) and entry.amount_total > 0,
            f"PPh Final {row['label']} {year}: omzet {row['turnover']:,.0f}, tax {row['tax']:,.0f},"
            f" entry {entry.name} {entry.amount_total:,.0f}",
        )
    pph_total = sum(entries.mapped("amount_total"))
    first = min(invoices(env, company).mapped("invoice_date"))
    last = max(fields.Date.context_today(env["res.users"]), max(entries.mapped("date")))
    start = first.replace(day=1)
    end = last.replace(day=calendar.monthrange(last.year, last.month)[1])
    report = env["athera.l10n.id.report"]
    pl = report.profit_loss(str(start), str(end), company.id)
    got, net = pl["totals"]["revenue"][0], pl["totals"]["net_profit"][0]
    check(
        same(got + deferred, revenue) and same(net, got - pph_total),
        f"laba rugi {start} .. {end}: revenue {got:,.0f} (+ {deferred:,.0f} still deferred = {revenue:,.0f})"
        f" - PPh Final {pph_total:,.0f} = net {net:,.0f}",
    )
    bs = report.balance_sheet(str(end), company.id)
    assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(same(assets, liab_equity), f"neraca balanced {assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin, context=dict(env.context, tz=TZ))
    for name in (
        "l10n_id",
        "athera_l10n_id_reports",
        "athera_l10n_id_pph_final",
        "athera_rental_fleet",
        "athera_rental_recurring",
    ):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    now = fields.Datetime.now().replace(minute=0, second=0, microsecond=0)
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True), fields.Date.context_today(env["res.users"]))
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        scenario(env(su=True), company, now)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

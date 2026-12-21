# Plantation demo scenario (erp-product Phase 6 step P.3, docs/PHASE6.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/plantation.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_l10n_id_pph_final, athera_l10n_id_payroll, athera_plantation
# installed (the glue athera_plantation_payroll auto-installs with athera_payroll).
# Creates the fictitious non-PKP company "Kebun Sawit Demo Athera" (PPh Final 0.5 %, no PPN) once (existing companies
# are not touched): an oil-palm estate in Kampar, Riau. Two afdeling, six blocks: A01-A03 and B01 mature (TM), B02
# immature (TBM) until it matures during the month, B03 immature (planted two years ago). Mandor Sutrisno (with a
# Mandor user without password), eight harvesters on the Indonesian daily payroll structure, piece-rate rule
# (basis 900 kg, daily wage 110,000, 45 / kg above basis, 60 / kg above 2x basis, penalties). Dated relative to today
# (day 0 = 30 days ago):
# - harvest sheets every third day (10 days), lines per harvester and block from a fixed seed, confirmed;
# - NPK bought (6,000 kg) and issued: pemupukan A01 (0.5 kg / tree), B02 and B03 (TBM); spraying B03 (HK only);
# - B02 TBM cost capitalised and the block made mature (TM) on day 12 -> bearer-plant asset; B03 capitalised to date;
# - crop prices: day 0-14 2,650 / kg, day 15 - today+15 2,720 / kg; five plasma farmers, two tickets each (one per
#   period) over the weighbridge with sortasi; Pak Darto has a 3,000,000 cash advance; period 1 billed (advance
#   deducted) and posted, period 2 left to bill;
# - sale contract 300,000 kg TBS at 3,050 / kg with PT PKS Sawit Makmur; three trips with the mill net and grading,
#   invoiced on the mill net and posted;
# - payroll run of this month computed: piece-rate inputs from the harvest sheets;
# - month-end PPh Final per invoiced month. Then checks every step and prints "CHECK ok ..." lines. Run it again to
#   re-check only.
import calendar
import random
from datetime import datetime, time, timedelta

import pytz

from odoo import Command, fields

COMPANY = "Kebun Sawit Demo Athera"
TZ = "Asia/Jakarta"
SEED = 31
MANDOR = ("Sutrisno (demo)", "kebun.mandor.demo")
HARVESTERS = [
    f"Pemanen {name} (demo)" for name in ("Agus", "Bambang", "Candra", "Dedi", "Eko", "Fajar", "Gilang", "Hadi")
]
SPRAYERS = ("Pekerja Rawat Iwan (demo)", "Pekerja Rawat Joni (demo)")
# code: afdeling, area ha, planting year offset (years ago), trees, state, average bunch weight kg
BLOCKS = {
    "A01": ("AFD1", 24.5, 12, 3332, "tm", 21.0),
    "A02": ("AFD1", 26.0, 11, 3536, "tm", 20.0),
    "A03": ("AFD1", 22.0, 9, 2992, "tm", 18.5),
    "B01": ("AFD2", 25.0, 8, 3400, "tm", 17.0),
    "B02": ("AFD2", 20.0, 4, 2720, "tbm", 9.0),
    "B03": ("AFD2", 12.0, 2, 1632, "tbm", 0.0),
}
MATURE_DAY = 12  # B02 becomes TM
RATE = {"basis": 900, "daily_wage": 110_000, "rate": 45, "rate2": 60, "penalty_unripe": 5_000, "penalty_stalk": 2_000}
TBS_COST = 1_500
NPK = ("Pupuk NPK 15-15-15 (demo)", 9_000, 6_000)  # name, cost per kg, kg bought
FIELD_WORK = [  # day, block, type, kg per tree (0 = no material), workers x HK
    (2, "A01", "fertilise", 0.5, 2),
    (3, "B02", "fertilise", 0.5, 2),
    (4, "B03", "fertilise", 0.25, 1),
    (5, "B03", "spray", 0.0, 2),
]
PRICES = [(0, 14, 2_650), (15, 45, 2_720)]  # day from, day to, price per kg
FARMERS = ["Pak Darto (demo)", "Bu Sri (demo)", "Pak Hasan (demo)", "Bu Lina (demo)", "Pak Rudi (demo)"]
FARMER_TICKETS = {  # farmer index: [(day, gross, tare, sortasi %)]
    0: [(6, 5_400, 2_100, 2.0), (18, 5_900, 2_150, 1.5)],
    1: [(7, 4_200, 1_900, 1.0), (19, 4_600, 1_950, 2.5)],
    2: [(8, 6_300, 2_250, 3.0), (21, 6_000, 2_200, 2.0)],
    3: [(9, 3_800, 1_850, 1.0), (23, 4_100, 1_900, 1.0)],
    4: [(10, 5_100, 2_000, 2.0), (25, 5_500, 2_050, 1.5)],
}
ADVANCE = 3_000_000
MILL = "PT PKS Sawit Makmur (demo)"
CONTRACT = (300_000, 3_050)  # kg, price per kg
TRIPS = [  # day, gross, tare, mill net, mill grading %
    (11, 32_400, 8_200, 24_010, 2.0),
    (20, 34_100, 8_300, 25_590, 1.5),
    (28, 33_800, 8_250, 25_320, 2.5),
]


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company, field="name"):
    return env[model].search([(field, "=", name), ("company_id", "=", company.id)], limit=1)


def utc(day, hour):
    """Naive UTC datetime of `hour` o'clock Asia/Jakarta on `day`."""
    local = pytz.timezone(TZ).localize(datetime.combine(day, time(hour)))
    return local.astimezone(pytz.utc).replace(tzinfo=None)


def harvest_plan(day0, today):
    """{date: [(harvester index, block code, bunches, loose kg, unripe, long stalk)]} from a fixed seed."""
    rnd = random.Random(SEED)
    plan = {}
    for n in range(1, 30, 3):
        date = day0 + timedelta(days=n)
        if date >= today:
            break
        blocks = [code for code, data in BLOCKS.items() if data[4] == "tm" or (code == "B02" and n >= MATURE_DAY)]
        lines = []
        for index in range(len(HARVESTERS)):
            block = blocks[(index + n) % len(blocks)]
            bunch = 18 if block == "B02" else 50
            lines.append(
                (
                    index,
                    block,
                    rnd.randint(bunch, bunch + 25),
                    rnd.randint(20, 60),
                    rnd.randint(0, 2),
                    rnd.randint(0, 3),
                )
            )
        plan[date] = lines
    return plan


def setup(env, today):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Lintas Kebun Km 31 (fiktif)",
            "city": "Kampar",
            "phone": "0762000031",
            "vat": "0000000000000031",  # fictitious NPWP (16 digits)
            "tz": TZ,
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    # Non-PKP: no PPN. Loading the chart gives the company's default taxes to every shared product (the crop products
    # too): take this company's taxes off them.
    company_taxes = env["account.tax"].with_context(active_test=False).search([("company_id", "=", company.id)])
    shared = (
        env["product.template"]
        .with_context(active_test=False)
        .search(
            [
                ("company_id", "=", False),
                "|",
                ("taxes_id", "in", company_taxes.ids),
                ("supplier_taxes_id", "in", company_taxes.ids),
            ]
        )
    )
    shared.write(
        {
            "taxes_id": [Command.unlink(tax.id) for tax in company_taxes],
            "supplier_taxes_id": [Command.unlink(tax.id) for tax in company_taxes],
        }
    )
    company.write({"account_sale_tax_id": False, "account_purchase_tax_id": False})
    company._athera_id_payroll_setup()
    if not env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1):
        env["stock.warehouse"].create({"name": "Gudang Kebun (demo)", "code": "KSDA", "company_id": company.id})
    accounts = env["account.account"].with_company(company)

    def account(code, name, kind):
        return accounts.create({"code": code, "name": name, "account_type": kind})

    material = account("51990031", "Biaya Pupuk dan Bahan Kebun (demo)", "expense")
    tbm = account("15990031", "Tanaman Belum Menghasilkan (demo)", "asset_non_current")
    contra = account("51990032", "Biaya TBM Dikapitalisasi (demo)", "expense")
    advance = account("11990031", "Pinjaman Petani Plasma (demo)", "asset_current")
    bearer = account("16990031", "Tanaman Menghasilkan (demo)", "asset_non_current")
    bearer_dep = account("16990032", "Akumulasi Penyusutan Tanaman (demo)", "asset_non_current")
    dep_expense = account("68990031", "Beban Penyusutan Tanaman (demo)", "expense")
    tax_expense = account("69990031", "Beban PPh Final (demo)", "expense")
    tax_payable = account("21990031", "Utang PPh Final (demo)", "liability_current")
    misc = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)
    company.write(
        {
            "athera_plt_estate": "Kebun Sawit Kampar (demo)",
            "athera_plt_daily_rate": RATE["daily_wage"],
            "athera_plt_material_account_id": material.id,
            "athera_plt_tbm_account_id": tbm.id,
            "athera_plt_tbm_contra_account_id": contra.id,
            "athera_plt_advance_account_id": advance.id,
            "athera_pph_final_type": "pt_perorangan",
            "athera_pph_final_start_year": today.year,
            "athera_pph_final_journal_id": misc.id,
            "athera_pph_final_expense_account_id": tax_expense.id,
            "athera_pph_final_payable_account_id": tax_payable.id,
        }
    )
    env["athera.asset.category"].create(
        {
            "name": "Tanaman Produktif Sawit (demo)",
            "company_id": company.id,
            "athera_plantation": True,
            "fiscal_group": "g4",
            "months": 25 * 12,
            "account_asset_id": bearer.id,
            "account_depreciation_id": bearer_dep.id,
            "account_expense_id": dep_expense.id,
            "account_disposal_id": dep_expense.id,
            "journal_id": misc.id,
        }
    )
    salary = env.ref("athera_payroll.component_basic").with_company(company).debit_account_id
    for xmlid in ("component_piece_wage", "component_piece_premium"):
        component = env.ref(f"athera_plantation_payroll.{xmlid}", raise_if_not_found=False)
        if component:
            component.with_company(company).debit_account_id = salary
    palm = env.ref("athera_plantation.crop_oil_palm")
    palm.product_id.with_company(company).standard_price = TBS_COST
    env["athera.plantation.rate"].create({"company_id": company.id, "crop_id": palm.id, "work_type": "harvest", **RATE})
    afd = {
        code: env["athera.plantation.afdeling"].create({"code": code, "name": name, "company_id": company.id})
        for code, name in (("AFD1", "Afdeling I"), ("AFD2", "Afdeling II"))
    }
    for code, (afdeling, area, age, trees, state, bjr) in BLOCKS.items():
        env["athera.plantation.block"].create(
            {
                "code": code,
                "company_id": company.id,
                "afdeling_id": afd[afdeling].id,
                "crop_id": palm.id,
                "area": area,
                "planting_year": today.year - age,
                "tree_count": trees,
                "state": state,
                "bunch_weight": bjr,
            }
        )
    mandor_user = (
        env["res.users"]
        .with_context(no_reset_password=True)
        .create(
            {
                "login": MANDOR[1],
                "name": f"Mandor {MANDOR[0]}",
                "company_id": company.id,
                "company_ids": [Command.set(company.ids)],
                "group_ids": [
                    Command.set([env.ref("base.group_user").id, env.ref("athera_plantation.group_mandor").id])
                ],
            }
        )
    )
    calendar_id = company.resource_calendar_id.id
    env["hr.employee"].create(
        {"name": f"Mandor {MANDOR[0]}", "company_id": company.id, "user_id": mandor_user.id, "tz": TZ}
    )
    nik = 1401000000000300
    daily = env.ref("athera_l10n_id_payroll.structure_daily")
    for n, name in enumerate(HARVESTERS + list(SPRAYERS), 1):
        env["hr.employee"].create(
            {
                "name": name,
                "company_id": company.id,
                "wage": 0,
                "contract_date_start": today.replace(day=1) - timedelta(days=400),
                "date_version": today.replace(day=1) - timedelta(days=400),
                "identification_id": str(nik + n),
                "athera_religion": "islam",
                "athera_structure_id": daily.id,
                "athera_tax_category": "nonpermanent_daily",
                "athera_daily_wage": 0,
                "resource_calendar_id": calendar_id,
                "tz": TZ,
            }
        )
    plasma = env.ref("athera_plantation.tag_plasma")
    for index, name in enumerate(FARMERS, 1):
        env["res.partner"].create(
            {
                "name": name,
                "company_id": company.id,
                "category_id": [Command.set(plasma.ids)],
                "country_id": env.ref("base.id").id,
                "phone": f"0812 7000 00{index:02d}",
            }
        )
    for name in (MILL, "Toko Tani Makmur (demo)"):
        env["res.partner"].create({"name": name, "company_id": company.id, "is_company": True})
    env["product.product"].create(
        {
            "name": NPK[0],
            "company_id": company.id,
            "is_storable": True,
            "uom_id": env.ref("uom.product_uom_kgm").id,
            "standard_price": NPK[1],
            "taxes_id": [Command.clear()],
            "supplier_taxes_id": [Command.clear()],
        }
    )
    return company


def scenario(env, company, today):
    day0 = today - timedelta(days=30)

    def day(n):
        return day0 + timedelta(days=n)

    palm = env.ref("athera_plantation.crop_oil_palm")
    blocks = {code: find(env, "athera.plantation.block", code, company, "code") for code in BLOCKS}
    employees = {name: find(env, "hr.employee", name, company) for name in HARVESTERS + list(SPRAYERS)}
    mandor = find(env, "hr.employee", f"Mandor {MANDOR[0]}", company)
    npk = find(env, "product.product", NPK[0], company)
    # NPK bought and billed
    vendor = find(env, "res.partner", "Toko Tani Makmur (demo)", company)
    order = env["purchase.order"].create(
        {
            "partner_id": vendor.id,
            "company_id": company.id,
            "date_order": utc(day(0), 9),
            "order_line": [Command.create({"product_id": npk.id, "product_qty": NPK[2], "price_unit": NPK[1]})],
        }
    )
    order.button_confirm()
    for move in order.picking_ids.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    order.picking_ids.button_validate()
    order.action_create_invoice()
    order.invoice_ids.write({"invoice_date": day(0)})
    order.invoice_ids.action_post()
    # field work before maturity
    for n, code, kind, per_tree, workers in FIELD_WORK:
        crew = SPRAYERS[:workers] if kind == "spray" else HARVESTERS[:workers]
        work = env["athera.plantation.work"].create(
            {
                "company_id": company.id,
                "block_id": blocks[code].id,
                "date": day(n),
                "work_type": kind,
                "mandor_id": mandor.id,
                "worker_ids": [Command.create({"employee_id": employees[name].id, "hk": 1}) for name in crew],
                "material_ids": [Command.create({"product_id": npk.id, "dosage_type": "tree", "dosage": per_tree})]
                if per_tree
                else [],
            }
        )
        work.action_done()
    blocks["B02"].action_make_mature(
        day(MATURE_DAY), find(env, "athera.asset.category", "Tanaman Produktif Sawit (demo)", company)
    )
    blocks["B03"].action_capitalise(today - timedelta(days=1))
    # harvest
    for date, lines in harvest_plan(day0, today).items():
        sheet = env["athera.plantation.harvest"].create(
            {
                "company_id": company.id,
                "mandor_id": mandor.id,
                "date": date,
                "line_ids": [
                    Command.create(
                        {
                            "employee_id": employees[HARVESTERS[index]].id,
                            "block_id": blocks[code].id,
                            "bunches": bunches,
                            "loose_kg": loose,
                            "unripe": unripe,
                            "long_stalk": stalk,
                        }
                    )
                    for index, code, bunches, loose, unripe, stalk in lines
                ],
            }
        )
        sheet.action_confirm()
    # plasma farmers
    prices = [
        env["athera.plantation.price"].create(
            {
                "company_id": company.id,
                "crop_id": palm.id,
                "date_from": day(start),
                "date_to": day(end),
                "price": price,
                "note": "Harga TBS penetapan Disbun Riau (demo, fiktif)",
            }
        )
        for start, end, price in PRICES
    ]
    farmers = [find(env, "res.partner", name, company) for name in FARMERS]
    cash = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    env["athera.plantation.advance"].create(
        {
            "company_id": company.id,
            "partner_id": farmers[0].id,
            "date": day(1),
            "description": "Pinjaman tunai pupuk (demo)",
            "amount": ADVANCE,
            "journal_id": cash.id,
        }
    ).action_post()
    for index, tickets in FARMER_TICKETS.items():
        for n, gross, tare, sortasi in tickets:
            if day(n) >= today:
                continue
            env["athera.plantation.ticket"].create(
                {
                    "company_id": company.id,
                    "direction": "in",
                    "date": utc(day(n), 10),
                    "partner_id": farmers[index].id,
                    "crop_id": palm.id,
                    "plate": f"BM 80{index}{n:02d} XY",
                    "driver": "Sopir petani (demo)",
                    "gross": gross,
                    "tare": tare,
                    "sortasi_pct": sortasi,
                }
            ).action_confirm()
    bills = prices[0].action_bill_all()
    bills = env["account.move"].search(bills["domain"])
    bills.write({"invoice_date": day(15)})
    bills.action_post()
    # mill
    mill = find(env, "res.partner", MILL, company)
    sale = env["sale.order"].create(
        {
            "partner_id": mill.id,
            "company_id": company.id,
            "date_order": utc(day(0), 9),
            "order_line": [
                Command.create(
                    {
                        "product_id": palm.product_id.id,
                        "product_uom_qty": CONTRACT[0],
                        "price_unit": CONTRACT[1],
                        "tax_ids": [Command.clear()],
                    }
                )
            ],
        }
    )
    sale.action_confirm()
    for index, (n, gross, tare, mill_net, grading) in enumerate(TRIPS, 1):
        if day(n) >= today:
            continue
        trip = env["athera.plantation.ticket"].create(
            {
                "company_id": company.id,
                "direction": "out",
                "date": utc(day(n), 7),
                "partner_id": mill.id,
                "sale_id": sale.id,
                "crop_id": palm.id,
                "plate": f"BM 90{index:02d} KS",
                "driver": "Sopir kebun (demo)",
                "gross": gross,
                "tare": tare,
            }
        )
        trip.action_confirm()
        trip.write({"mill_net": mill_net, "mill_grading_pct": grading})
    invoice = sale._create_invoices()
    invoice.write({"invoice_date": today})
    invoice.action_post()
    # payroll of this month: piece-rate inputs
    run = env["athera.payroll.run"].create({"company_id": company.id, "date_from": today.replace(day=1)})
    run.action_generate()
    run.action_compute()
    # PPh Final per invoiced month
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
        return currency.is_zero(x - y)

    Block = env["athera.plantation.block"]
    blocks = Block.search([("company_id", "=", company.id)])
    check(len(blocks) == len(BLOCKS), f"{len(blocks)} blocks, {sum(blocks.mapped('area')):,.1f} ha")
    check(all(b.analytic_account_id.name == b.code for b in blocks), "every block has its own analytic account")
    states = {b.code: b.state for b in blocks}
    check(
        states == {"A01": "tm", "A02": "tm", "A03": "tm", "B01": "tm", "B02": "tm", "B03": "tbm"},
        f"block states {states}",
    )
    # harvest
    sheets = env["athera.plantation.harvest"].search([("company_id", "=", company.id), ("state", "=", "done")])
    lines = sheets.line_ids
    harvested = sum(lines.mapped("total_kg"))
    check(len(sheets) >= 9, f"{len(sheets)} harvest sheets confirmed, {len(lines)} lines, {harvested:,.0f} kg")
    for line in lines:
        expected = round(line.bunches * line.block_id.bunch_weight) + line.loose_kg
        if not same(line.total_kg, expected):
            check(False, f"harvest line kg {line.total_kg} = janjang x BJR + brondolan {expected}")
    check(True, "every harvest line kg = janjang x BJR + brondolan")
    received = sum(sheets.picking_id.move_ids.filtered(lambda m: m.state == "done").mapped("quantity"))
    check(same(received, harvested), f"harvest receipts {received:,.0f} kg = harvest sheets, one move per block")
    b02 = blocks.filtered(lambda b: b.code == "B02")
    early = lines.filtered(lambda line: line.block_id == b02 and line.date < b02.mature_date)
    check(not early, f"B02 harvested only after it matured on {b02.mature_date}")
    # piece-rate
    rate = env["athera.plantation.rate"].search([("company_id", "=", company.id), ("work_type", "=", "harvest")])
    wages = sheets.wage_ids
    for wage in wages:
        day_lines = wage.sheet_id.line_ids.filtered(lambda line, wage=wage: line.employee_id == wage.employee_id)
        qty = sum(day_lines.mapped("total_kg"))
        base, premium, penalty = rate._pay(qty, sum(day_lines.mapped("unripe")), sum(day_lines.mapped("long_stalk")))
        if not (same(wage.total, base + premium - penalty) and same(wage.quantity, qty)):
            check(False, f"piece-rate {wage.employee_id.name} {wage.date}")
    check(
        len(wages) == len(lines),
        f"piece-rate pay per worker-day ({len(wages)}): wage {sum(wages.mapped('wage')):,.0f} + premium"
        f" {sum(wages.mapped('premium')):,.0f} - penalties {sum(wages.mapped('penalty')):,.0f}",
    )
    # field work and TBM
    works = env["athera.plantation.work"].search([("company_id", "=", company.id), ("state", "=", "done")])
    for code in ("A01", "B02", "B03"):
        block = blocks.filtered(lambda b, code=code: b.code == code)
        issued = sum(works.filtered(lambda w, block=block: w.block_id == block).material_ids.mapped("quantity"))
        cost = block._cost(fields.Date.to_date("2000-01-01"), fields.Date.context_today(block))[block.id]
        check(same(cost, issued * NPK[1]), f"{code}: NPK {issued:,.0f} kg issued, cost on its analytic {cost:,.0f}")
    asset = b02.asset_id
    caps = b02.capitalisation_ids
    check(
        asset.state == "running"
        and same(asset.original_value, sum(caps.filtered(lambda c: c.amount > 0).mapped("amount")))
        and asset.fiscal_group == "g4",
        f"B02 TM on {b02.mature_date}: TBM {asset.original_value:,.0f} -> asset {asset.name} (fiscal Kelompok 4)",
    )
    b03 = blocks.filtered(lambda b: b.code == "B03")
    check(
        b03.tbm_balance > 0
        and same(b03.tbm_balance, b03._cost(fields.Date.to_date("2000-01-01"), b03.tbm_capitalised_to)[b03.id]),
        f"B03 TBM capitalised to {b03.tbm_capitalised_to}: {b03.tbm_balance:,.0f}",
    )
    # plasma
    Ticket = env["athera.plantation.ticket"]
    bought = Ticket.search([("company_id", "=", company.id), ("direction", "=", "in"), ("state", "=", "done")])
    for ticket in bought:
        net = ticket.gross - ticket.tare
        final = net - round(net * ticket.sortasi_pct / 100)
        if not (same(ticket.net_final, final) and same(ticket.price, ticket.price_id.price)):
            check(False, f"ticket {ticket.name} net / price")
    orders = bought.purchase_id
    check(
        len(orders) == len({(t.partner_id, t.price_id) for t in bought}),
        f"{len(bought)} farmer tickets ({sum(bought.mapped('net_final')):,.0f} kg after sortasi) on {len(orders)}"
        " purchase orders, one per farmer and price period",
    )
    billed = bought.filtered("billed")
    check(
        billed and all(t.price_id == billed[0].price_id for t in billed),
        f"period 1 billed ({len(billed)} tickets), period 2 left to bill",
    )
    advance = env["athera.plantation.advance"].search([("company_id", "=", company.id)])
    darto_bill = billed.filtered(lambda t: t.partner_id == advance.partner_id).purchase_id.invoice_ids
    check(
        same(advance.deducted, ADVANCE) and same(advance.balance, 0) and darto_bill.state == "posted",
        f"advance {advance.name} {ADVANCE:,.0f} deducted on {darto_bill.name} (bill {darto_bill.amount_total:,.0f})",
    )
    check(
        not billed.purchase_id.invoice_ids.invoice_line_ids.filtered("athera_plt_pph22"),
        "no PPh 22 on farmer bills (estate is not a collector)",
    )
    # mill
    trips = Ticket.search([("company_id", "=", company.id), ("direction", "=", "out"), ("state", "=", "done")])
    sale = trips.sale_id
    delivered = sum(trips.mapped("mill_net_final"))
    check(
        len(trips) == len(TRIPS) and same(sale.order_line.qty_delivered, delivered),
        f"{len(trips)} trips to {sale.partner_id.name}: estate {sum(trips.mapped('net_final')):,.0f} kg, mill net"
        f" after grading {delivered:,.0f} kg, shrink {sum(trips.mapped('shrink_kg')):,.0f} kg",
    )
    invoice = sale.invoice_ids.filtered(lambda m: m.state == "posted")
    revenue = sum(invoices(env, company).mapped("amount_untaxed"))
    check(
        same(invoice.amount_total, delivered * CONTRACT[1]) and same(revenue, invoice.amount_untaxed),
        f"mill invoice {invoice.name} {invoice.amount_total:,.0f} = mill net x {CONTRACT[1]:,}",
    )
    tbs = env.ref("athera_plantation.crop_oil_palm").product_id
    warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    on_hand = tbs.with_company(company).with_context(warehouse_id=warehouse.id).qty_available
    expected = harvested + sum(bought.mapped("net_final")) - sum(trips.mapped("net_final"))
    check(same(on_hand, expected), f"TBS on hand {on_hand:,.0f} kg = harvest + bought - delivered")
    # payroll
    run = env["athera.payroll.run"].search([("company_id", "=", company.id)], limit=1, order="date_from desc")
    month_wages = wages.filtered(lambda w: run.date_from <= w.date <= run.date_to)
    codes = ("PLT_WAGE", "PLT_PREMIUM")
    inputs = run.slip_ids.input_ids.filtered(lambda i: i.component_id.code in codes)
    lines = run.slip_ids.line_ids.filtered(lambda line: line.code in codes)
    check(
        run.stage == "computed"
        and same(sum(inputs.mapped("amount")), sum(month_wages.mapped("total")))
        and abs(sum(lines.mapped("amount")) - sum(inputs.mapped("amount"))) <= len(lines),
        f"payroll {run.name}: piece-rate inputs {sum(inputs.mapped('amount')):,.2f} = pay of the harvest sheets in"
        f" the month; on {len(run.slip_ids.filtered('input_ids'))} payslips (rounded)"
        f" {sum(lines.mapped('amount')):,.0f}",
    )
    # PPh Final, P&L, BS
    entries = env["account.move"].search(
        [("company_id", "=", company.id), ("ref", "=like", "PPh Final UMKM %"), ("state", "=", "posted")]
    )
    check(entries, f"PPh Final entries posted: {', '.join(entries.mapped('ref'))}")
    for entry in entries:
        row = env["athera.pph.final"].monthly(entry.date.year, company.id)["months"][entry.date.month - 1]
        check(
            same(row["tax"], currency.round(row["turnover"] * 0.005)),
            f"PPh Final {row['label']}: omzet {row['turnover']:,.0f}, tax {row['tax']:,.0f}",
        )
    today = fields.Date.context_today(env["res.users"])
    start = (today - timedelta(days=30)).replace(day=1)
    end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    report = env["athera.l10n.id.report"]
    pl = report.profit_loss(str(start), str(end), company.id)
    got, net = pl["totals"]["revenue"][0], pl["totals"]["net_profit"][0]
    check(same(got, revenue), f"laba rugi {start} .. {end}: revenue {got:,.0f}, net {net:,.0f}")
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
        "athera_l10n_id_payroll",
        "athera_plantation",
        "athera_plantation_payroll",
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
        scenario(env(su=True), company, today)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

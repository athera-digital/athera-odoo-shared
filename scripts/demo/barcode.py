# Barcode demo scenario (erp-product Phase 5 step B3.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/barcode.py
#
# Needs: stock, barcodes_gs1_nomenclature, athera_stock_barcode installed (l10n_id optional: chart for the company).
# Creates the fictitious wholesale company "Grosir Demo Athera" once (existing companies are not touched): warehouse
# GRSR with shelves Rak A1 / Rak A2 (location barcodes), GS1 nomenclature, operation-type barcodes and scan rules,
# a warehouse staff (inventory user) and a warehouse head (inventory administrator) without password, and four
# products with internal GTINs (prefix 20, in-store range): coffee, sugar (+ box of 12 with its own ITF-14), UHT milk
# tracked by lot (GS1-128 labels with lot + quantity) and a handheld scanner tracked by serial. All scans run as the
# staff through the same server methods as the scan screen:
# 1. receipt: unknown barcode refused, box scan = 12, GS1 lot + quantity, serial twice refused, validate before the
#    destination shelf refused, coffee short (20 of 24) -> backorder wizard -> backorder of 4 left unscanned;
# 2. internal transfer Rak A1 -> Rak A2 (source mandatory, only products in the document, every line scanned);
# 3. batch of two deliveries: scans fill the earliest delivery first, product outside the batch refused, put in pack;
# 4. stock count of Rak A1: one coffee missing, the staff cannot apply (company option off), the head sees the
#    system quantity and applies.
# Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check the end state only.
from datetime import timedelta

from odoo import Command, fields
from odoo.tools.barcode import get_barcode_check_digit

COMPANY = "Grosir Demo Athera"
ORIGIN = "Demo Barcode"
USERS = {  # key: (login, name, groups)
    "staff": (
        "grosir.demo.staf",
        "Staf Gudang (demo)",
        (
            "stock.group_stock_user",
            "stock.group_stock_multi_locations",
            "stock.group_production_lot",
            "stock.group_tracking_lot",
        ),
    ),
    "head": (
        "grosir.demo.kepala",
        "Kepala Gudang (demo)",
        (
            "stock.group_stock_manager",
            "stock.group_stock_multi_locations",
            "stock.group_production_lot",
            "stock.group_tracking_lot",
        ),
    ),
}
VENDOR = "PT Pemasok Sembako Contoh (demo)"
CUSTOMERS = ("Toko Contoh Makmur (demo)", "Warung Contoh Sejahtera (demo)")
SHELVES = {"A1": ("Rak A1", "LOC-GRS-A1"), "A2": ("Rak A2", "LOC-GRS-A2")}
OP_BARCODES = {"in": "OP-GRS-IN", "out": "OP-GRS-OUT", "int": "OP-GRS-INT"}


def ean13(body12):
    return body12 + str(get_barcode_check_digit(body12 + "0"))


def itf14(body13):
    return body13 + str(get_barcode_check_digit(body13 + "0"))


PRODUCTS = {  # key: (name, internal EAN-13, tracking)
    "coffee": ("Kopi Bubuk 250 g (demo)", ean13("200000000001"), False),
    "sugar": ("Gula Pasir 1 kg (demo)", ean13("200000000002"), False),
    "milk": ("Susu UHT 1 L (demo)", ean13("200000000003"), "lot"),
    "scanner": ("Pemindai Genggam (demo)", ean13("200000000004"), "serial"),
}
SUGAR_BOX = itf14("1" + PRODUCTS["sugar"][1][:12])  # box of 12, GTIN-14 indicator 1
MILK_LOT = "UHT-2612A"
SERIALS = ("SN-GRS-0001", "SN-GRS-0002")


def gs1(key, qty, lot):
    """GS1-128 label: (01) GTIN-14 (30) quantity <GS> (10) lot."""
    return "01" + "0" + PRODUCTS[key][1] + "30" + str(qty) + "\x1d" + "10" + lot


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def user(env, key):
    return env["res.users"].search([("login", "=", USERS[key][0])], limit=1)


def product(env, key, company):
    return env["product.product"].search([("barcode", "=", PRODUCTS[key][1]), ("company_id", "=", company.id)])


def shelf(env, key, company):
    return env["stock.location"].search([("barcode", "=", SHELVES[key][1]), ("company_id", "=", company.id)])


def warehouse(env, company):
    return env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Grosir No. 14 (fiktif)",
            "city": "Semarang",
            "phone": "024000014",
            "nomenclature_id": env.ref("barcodes_gs1_nomenclature.default_gs1_nomenclature").id,
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if "account.chart.template" in env and env["ir.module.module"].search([("name", "=", "l10n_id")]).state == (
        "installed"
    ):
        env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    wh = warehouse(env, company) or env["stock.warehouse"].create(
        {"name": "Gudang Grosir (demo)", "code": "GRSR", "company_id": company.id}
    )
    for name, barcode in SHELVES.values():
        env["stock.location"].create(
            {"name": name, "location_id": wh.lot_stock_id.id, "barcode": barcode, "company_id": company.id}
        )
    wh.in_type_id.write({"barcode": OP_BARCODES["in"], "athera_scan_dest": "mandatory", "athera_require_lot": True})
    wh.out_type_id.write({"barcode": OP_BARCODES["out"], "athera_restrict_product": True})
    wh.int_type_id.write(
        {
            "barcode": OP_BARCODES["int"],
            "athera_scan_source": "mandatory",
            "athera_restrict_product": True,
            "athera_full_scan": True,
        }
    )
    for login, name, groups in USERS.values():
        env["res.users"].with_context(no_reset_password=True).create(
            {
                "login": login,
                "name": name,
                "company_id": company.id,
                "company_ids": [Command.set(company.ids)],
                "group_ids": [Command.set([env.ref("base.group_user").id, *(env.ref(g).id for g in groups)])],
            }
        )
    env["res.partner"].create(
        [
            {"name": name, "company_id": company.id, "is_company": True, "country_id": env.ref("base.id").id}
            for name in (VENDOR, *CUSTOMERS)
        ]
    )
    for name, barcode, tracking in PRODUCTS.values():
        env["product.product"].create(
            {"name": name, "is_storable": True, "tracking": tracking, "barcode": barcode, "company_id": company.id}
        )
    sugar = product(env, "sugar", company)
    box = env["uom.uom"].create(
        {"name": "Dus isi 12 (demo)", "relative_factor": 12, "relative_uom_id": sugar.uom_id.id}
    )
    env["product.uom"].create({"product_id": sugar.id, "uom_id": box.id, "barcode": SUGAR_BOX})
    return company


def partner(env, name, company):
    return env["res.partner"].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def picking(env, picking_type, src, dest, lines, partner_rec, scheduled=None):
    vals = {
        "picking_type_id": picking_type.id,
        "location_id": src.id,
        "location_dest_id": dest.id,
        "partner_id": partner_rec.id,
        "origin": ORIGIN,
        "move_ids": [
            Command.create(
                {"product_id": p.id, "product_uom_qty": q, "location_id": src.id, "location_dest_id": dest.id}
            )
            for p, q in lines
        ],
    }
    if scheduled:
        vals["scheduled_date"] = scheduled
    rec = env["stock.picking"].create(vals)
    rec.action_confirm()
    rec.action_assign()
    return rec


class Scanner:
    """Plays the scan screen: keeps the context between scans like the browser does."""

    def __init__(self, record):
        self.record, self.ctx, self.res = record, {}, {}

    def scan(self, code, ok=True, message=None):
        self.res = self.record.athera_barcode_scan(code, self.ctx)
        if self.res["ok"] != ok:
            raise AssertionError(f"scan {code!r}: {self.res['message']}")
        self.ctx = self.res["ctx"]
        if message:
            check(True, f"{message}: {self.res['message']}")
        return self.res


def lines_of(rec, key, company):
    return rec.move_line_ids.filtered(lambda ml: ml.product_id == product(rec.env, key, company))


def receipt(env, staff_env, company):
    wh = warehouse(env, company)
    p = {k: product(env, k, company) for k in PRODUCTS}
    rec = picking(
        env,
        wh.in_type_id,
        env.ref("stock.stock_location_suppliers"),
        wh.lot_stock_id,
        [(p["coffee"], 24), (p["sugar"], 48), (p["milk"], 20), (p["scanner"], 2)],
        partner(env, VENDOR, company),
    )
    opened = staff_env["athera.barcode"].open_document(OP_BARCODES["in"])
    listing = staff_env["athera.barcode"].get_type_pickings(opened["type_id"])
    check(
        opened["screen"] == "type" and rec.name in [r["name"] for r in listing["pickings"]],
        f"scan {OP_BARCODES['in']} on the main menu lists receipt {rec.name}",
    )
    s = Scanner(staff_env["stock.picking"].browse(rec.id))
    s.scan("2999999999999", ok=False, message="unknown barcode refused")
    s.scan(PRODUCTS["coffee"][1])
    s.record.athera_barcode_set_qty(s.ctx["line_id"], 20)
    for _box in range(4):
        s.scan(SUGAR_BOX)
    check(lines_of(rec, "sugar", company).athera_qty_scanned == 48, "4 boxes of sugar scanned = 48 units")
    s.scan(gs1("milk", 20, MILK_LOT))
    milk = lines_of(rec, "milk", company)
    check(
        milk.athera_qty_scanned == 20 and milk.lot_name == MILK_LOT,
        f"GS1-128 label: milk 20 units, lot {MILK_LOT}",
    )
    s.scan(PRODUCTS["scanner"][1], message="serial product asks its serial")
    s.scan(SERIALS[0])
    s.scan(PRODUCTS["scanner"][1])
    s.scan(SERIALS[0], ok=False, message="same serial twice refused")
    s.scan(PRODUCTS["scanner"][1])
    s.scan(SERIALS[1])
    serials = lines_of(rec, "scanner", company)
    check(
        sorted(serials.mapped("lot_name")) == list(SERIALS) and serials.mapped("quantity") == [1, 1],
        f"serials {', '.join(SERIALS)} on their own lines",
    )
    s.scan("ATH.VALIDATE", ok=False, message="validate before the destination shelf refused")
    s.scan(SHELVES["A1"][1], message="destination shelf")
    res = s.scan("ATH.VALIDATE")
    action = res["action"]
    check(action and action["res_model"] == "stock.backorder.confirmation", "coffee short -> backorder question")
    wizard = staff_env[action["res_model"]].with_context(action["context"]).create({})
    wizard.process()
    backorder = rec.backorder_ids
    check(
        rec.state == "done"
        and rec.athera_scan_validated
        and rec.athera_scan_user_id == user(env, "staff")
        and lines_of(rec, "coffee", company).quantity == 20,
        f"receipt {rec.name} done, validated by scan by {rec.athera_scan_user_id.name}, coffee 20",
    )
    check(
        backorder.move_ids.product_id == p["coffee"]
        and backorder.move_ids.product_uom_qty == 4
        and not backorder.athera_scan_validated,
        f"backorder {backorder.name}: coffee 4 left, not scanned",
    )
    a1 = shelf(env, "A1", company)
    check(
        all(ml.location_dest_id == a1 for ml in rec.move_line_ids),
        f"every received line on {a1.display_name}",
    )
    return rec


def internal(env, staff_env, company):
    wh = warehouse(env, company)
    a1, a2 = shelf(env, "A1", company), shelf(env, "A2", company)
    rec = picking(env, wh.int_type_id, a1, a2, [(product(env, "sugar", company), 24)], env["res.partner"])
    s = Scanner(staff_env["stock.picking"].browse(rec.id))
    s.scan(SUGAR_BOX, ok=False, message="internal: product before the source shelf refused")
    s.scan(SHELVES["A1"][1])
    s.scan(PRODUCTS["coffee"][1], ok=False, message="internal: product outside the transfer refused")
    s.scan(SUGAR_BOX)
    s.scan("ATH.VALIDATE", ok=False, message="internal: validate with 12 of 24 refused (every line)")
    s.scan(SUGAR_BOX)
    s.scan(SHELVES["A2"][1])
    s.scan("ATH.VALIDATE")
    sugar = product(env, "sugar", company)
    check(
        rec.state == "done"
        and rec.athera_scan_validated
        and sugar.with_context(location=a2.id).qty_available == 24
        and sugar.with_context(location=a1.id).qty_available == 24,
        f"internal {rec.name} done: sugar 24 on {a1.name}, 24 on {a2.name}",
    )
    return rec


def deliveries(env, staff_env, company):
    wh = warehouse(env, company)
    p = {k: product(env, k, company) for k in PRODUCTS}
    customer = env.ref("stock.stock_location_customers")
    now = fields.Datetime.now()
    late = picking(
        env,
        wh.out_type_id,
        wh.lot_stock_id,
        customer,
        [(p["coffee"], 3), (p["sugar"], 12)],
        partner(env, CUSTOMERS[1], company),
        now + timedelta(days=2),
    )
    early = picking(
        env,
        wh.out_type_id,
        wh.lot_stock_id,
        customer,
        [(p["coffee"], 5), (p["milk"], 4)],
        partner(env, CUSTOMERS[0], company),
        now + timedelta(days=1),
    )
    batch = env["stock.picking.batch"].create(
        {
            "picking_ids": [Command.set((late | early).ids)],
            "picking_type_id": wh.out_type_id.id,
            "company_id": company.id,
        }
    )
    batch.action_confirm()
    opened = staff_env["athera.barcode"].open_document(batch.name)
    check(opened == {"ok": True, "screen": "batch", "id": batch.id}, f"scan {batch.name} opens the batch")
    s = Scanner(staff_env["stock.picking.batch"].browse(batch.id))
    s.scan(SHELVES["A1"][1])
    for _i in range(5):
        s.scan(PRODUCTS["coffee"][1])
    check(
        lines_of(early, "coffee", company).athera_qty_scanned == 5
        and not lines_of(late, "coffee", company).athera_qty_scanned,
        f"5 coffee scans fill the earliest delivery {early.name} first",
    )
    for _i in range(3):
        s.scan(PRODUCTS["coffee"][1])
    s.scan(gs1("milk", 4, MILK_LOT))
    s.scan(SUGAR_BOX)
    check(
        lines_of(late, "coffee", company).athera_qty_scanned == 3
        and lines_of(early, "milk", company).athera_qty_scanned == 4
        and lines_of(late, "sugar", company).athera_qty_scanned == 12,
        f"then {late.name}: coffee 3, sugar 1 box; milk lot {MILK_LOT} 4 on {early.name}",
    )
    s.scan(PRODUCTS["scanner"][1], ok=False, message="batch: product outside the batch refused")
    s.scan("ATH.PACK", message="put in pack")
    s.scan("ATH.VALIDATE")
    check(
        batch.state == "done" and all(p.state == "done" and p.athera_scan_validated for p in late | early),
        f"batch {batch.name} done: {early.name} + {late.name} validated by scan",
    )
    return batch


def count(env, company):
    staff, head = user(env, "staff"), user(env, "head")
    a1 = shelf(env, "A1", company)
    Quant = env["stock.quant"]
    staff_q = Quant.with_user(staff).with_context(allowed_company_ids=[company.id])
    head_q = Quant.with_user(head).with_context(allowed_company_ids=[company.id])
    opened = (
        env["athera.barcode"]
        .with_user(staff)
        .with_context(allowed_company_ids=[company.id])
        .open_document(SHELVES["A1"][1])
    )
    check(opened["screen"] == "count" and opened["location_id"] == a1.id, f"scan {SHELVES['A1'][1]} opens a count")
    res = staff_q.athera_barcode_count_scan(PRODUCTS["coffee"][1], {})
    check(not res["ok"], f"count: product before the shelf refused: {res['message']}")
    ctx = staff_q.athera_barcode_count_scan(SHELVES["A1"][1], {})["ctx"]

    def scan(code):
        nonlocal ctx
        res = staff_q.athera_barcode_count_scan(code, ctx)
        if not res["ok"]:
            raise AssertionError(f"count scan {code!r}: {res['message']}")
        ctx = res["ctx"]
        return res

    res = scan(PRODUCTS["coffee"][1])
    staff_q.athera_barcode_count_set(res["ctx"]["quant_id"], 11, ctx)  # 11 on the shelf, typed
    scan(gs1("milk", 16, MILK_LOT))
    for serial in SERIALS:
        scan(PRODUCTS["scanner"][1])
        scan(serial)
    res = scan(SUGAR_BOX)
    rows = {(r["product"], r["lot"]): r for r in res["data"]["rows"]}
    check(
        len(rows) == 5 and all(r["expected"] is None for r in rows.values()),
        "count: 5 rows counted (coffee, milk lot, 2 serials, sugar), staff does not see the system quantity",
    )
    res = staff_q.athera_barcode_count_scan("ATH.VALIDATE", ctx)
    check(not res["ok"], f"count: staff cannot apply (company option off): {res['message']}")
    data = head_q.athera_barcode_count_data({"location_id": a1.id})
    coffee_row = next(r for r in data["rows"] if r["product"] == PRODUCTS["coffee"][0])
    check(
        coffee_row["expected"] == 12 and coffee_row["counted"] == 11 and coffee_row["difference"] == -1,
        "head sees coffee system 12, counted 11, difference -1",
    )
    res = head_q.athera_barcode_count_scan("ATH.VALIDATE", {"location_id": a1.id})
    check(res["ok"], f"head applies the count: {res['message']}")


def verify(env, company):
    staff = user(env, "staff")
    p = {k: product(env, k, company) for k in PRODUCTS}
    a1, a2 = shelf(env, "A1", company), shelf(env, "A2", company)
    Picking = env["stock.picking"]
    mine = [("company_id", "=", company.id), ("origin", "=", ORIGIN)]
    scanned = Picking.search([*mine, ("athera_scan_validated", "=", True)])
    check(
        len(scanned) == 4 and set(scanned.mapped("state")) == {"done"} and scanned.athera_scan_user_id == staff,
        f"4 transfers validated by scan by {staff.name}: {', '.join(scanned.mapped('name'))}",
    )
    backorder = Picking.search([*mine, ("state", "not in", ("done", "cancel"))])
    check(
        len(backorder) == 1 and backorder.move_ids.product_id == p["coffee"] and backorder.backorder_id,
        f"open backorder {backorder.name} (coffee {backorder.move_ids.product_uom_qty:g}) from "
        f"{backorder.backorder_id.name}",
    )

    def qty(key, location, lot=None):
        ctx = {"location": location.id}
        if lot:
            ctx["lot_id"] = env["stock.lot"].search([("name", "=", lot), ("product_id", "=", p[key].id)]).id
        return p[key].with_context(**ctx).qty_available

    figures = {
        "coffee A1": qty("coffee", a1),
        "sugar A1": qty("sugar", a1),
        "sugar A2": qty("sugar", a2),
        "milk A1": qty("milk", a1, MILK_LOT),
        "scanner A1": qty("scanner", a1),
    }
    check(
        figures == {"coffee A1": 11, "sugar A1": 12, "sugar A2": 24, "milk A1": 16, "scanner A1": 2},
        "stock " + ", ".join(f"{k} {v:g}" for k, v in figures.items()),
    )
    lots = env["stock.lot"].search([("product_id", "=", p["scanner"].id)]).mapped("name")
    check(sorted(lots) == list(SERIALS), f"serials created from the receipt scans: {', '.join(sorted(lots))}")
    overview = env["athera.barcode"].overview_figures(company.id)
    check(
        overview["count_differences"] == 0,
        "overview: scanned today {scanned_today}, this month {scanned_month} ({scanned_share_month} % of done), "
        "open count lines {counts_open}, differences {count_differences}".format(**overview),
    )
    main = env["athera.barcode"].with_user(staff).with_context(allowed_company_ids=[company.id]).get_main_data()
    receipt_row = next(t for t in main["types"] if t["id"] == warehouse(env, company).in_type_id.id)
    check(receipt_row["ready"] + receipt_row["waiting"] >= 1, "main menu shows the receipt type with the backorder")
    report = env["ir.actions.report"]
    html, _ = report._render_qweb_html("athera_stock_barcode.action_report_command_sheet", company.ids)
    check(b"ATH.VALIDATE" in html, "command sheet renders")
    types = (
        warehouse(env, company).in_type_id | warehouse(env, company).out_type_id | warehouse(env, company).int_type_id
    )
    html, _ = report._render_qweb_html("athera_stock_barcode.action_report_picking_type_barcodes", types.ids)
    check(all(code.encode() in html for code in OP_BARCODES.values()), "operation-type barcode sheet renders")
    for view in ("list", "form", "search", "pivot", "graph"):
        Picking.with_user(user(env, "head")).get_view(view_type=view)
    check(True, "transfer views load for the warehouse head (list, form, search, pivot, graph)")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in ("stock", "barcodes_gs1_nomenclature", "athera_stock_barcode"):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True))
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        staff_env = env(user=user(env, "staff"))
        receipt(env, staff_env, company)
        internal(env, staff_env, company)
        deliveries(env, staff_env, company)
        count(env, company)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

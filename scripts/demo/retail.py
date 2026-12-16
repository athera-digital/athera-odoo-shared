# Retail demo scenario (erp-product Phase 1 step 7.3, docs/RETAIL.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/retail.py
#
# Needs: point_of_sale, pos_loyalty, purchase_stock, athera_l10n_id_reports, athera_retail installed.
# Creates the fictitious PKP company "Toko Demo Athera" once (existing companies are not touched):
# two shops (warehouse + POS each); T-shirt variants with barcodes, a weighed item; a reordering rule
# -> RFQ -> receipt -> vendor bill; transfer to shop 2; POS sales with barcode lookup, weighed qty,
# a 10 % promotion, member points, "QRIS (statis)" and a refund; stock count; PPN digunggung recap,
# laba rugi, neraca. Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check only.
from datetime import date

from lxml import etree

from odoo import Command, fields

COMPANY = "Toko Demo Athera"
SUPPLIER = "CV Grosir Contoh (demo)"
MEMBER = "Pelanggan Member (demo)"
SHOPS = {  # warehouse code: (warehouse name, POS config name)
    "TDA1": ("Toko Demo Pusat", "Kasir Toko Pusat"),
    "TDA2": ("Toko Demo Cabang", "Kasir Toko Cabang"),
}
SHIRT = "Kaos Polos (demo)"
SHIRT_PRICE, SHIRT_COST = 80_000, 40_000
SIZES = {"S": "8990000000011", "M": "8990000000028"}  # fictitious barcodes
SOAP = "Sabun Mandi (demo)"
SOAP_PRICE, SOAP_COST, SOAP_BARCODE = 5_000, 3_000, "8990000000035"
SOAP_MIN, SOAP_MAX = 10, 50
RICE = "Beras Curah (demo)"
RICE_PRICE, RICE_COST, RICE_QTY = 15_000, 12_000, 25  # per kg, weighed at the till
SHIRT_QTY = 10  # per size
TRANSFER = {("S",): 4, ("M",): 4, (SOAP,): 20}
PROMO = "Promo Kaos 10% (demo)"
PROMO_RATE = 0.10
LOYALTY = "Member Toko Demo"
POINTS_PER_RUPIAH = 0.001  # 1 point per Rp 1,000 spent (tax included)
SOAP_COUNTED = 27  # stock count at shop 1: one bar missing


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def shirt(env, company, size):
    return env["product.product"].search(
        [
            ("product_tmpl_id.name", "=", SHIRT),
            ("company_id", "=", company.id),
            ("product_template_attribute_value_ids.name", "=", size),
        ]
    )


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Pasar No. 7 (fiktif)",
            "city": "Bandung",
            "phone": "022000001",
            "vat": "0000000000000005",  # fictitious NPWP (16 digits), PKP
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    company.write({"inventory_valuation": "real_time", "cost_method": "average"})
    ref = env["account.chart.template"].with_company(company).ref
    ppn, exempt = ref("tax_ST4"), ref("tax_ST2")  # PPN 12 % DPP 11/12; PPN dibebaskan (basic food)
    # CE 20 books stock count differences only when the adjustment location has an account
    adjustment = env["stock.location"].search([("usage", "=", "inventory"), ("company_id", "=", company.id)])
    adjustment.valuation_account_id = ref("l10n_id_66110130")  # Stock Variation

    warehouses = env["stock.warehouse"].search([("company_id", "=", company.id)], order="id")
    for code, (name, _config) in SHOPS.items():
        if warehouses.filtered(lambda wh, c=code: wh.code == c):
            continue
        spare = warehouses.filtered(lambda wh: wh.code not in SHOPS)[:1]
        if spare:  # the warehouse CE made for the company becomes shop 1
            spare.write({"name": name, "code": code})
        else:
            warehouses |= env["stock.warehouse"].create({"name": name, "code": code, "company_id": company.id})
    warehouses = warehouses.sorted(lambda wh: wh.code)

    supplier = env["res.partner"].create(
        {"name": SUPPLIER, "company_id": company.id, "is_company": True, "city": "Bandung"}
    )
    env["res.partner"].create({"name": MEMBER, "company_id": company.id, "phone": "081200000001"})
    category = env["product.category"].create({"name": "Barang Dagang (demo)"})
    category.with_company(company).write({"property_cost_method": "average", "property_valuation": "real_time"})
    common = {
        "type": "consu",
        "is_storable": True,
        "categ_id": category.id,
        "available_in_pos": True,
        "supplier_taxes_id": [Command.clear()],  # demo keeps purchases without PPN masukan
        "company_id": company.id,
    }

    size = env["product.attribute"].create(
        {
            "name": "Ukuran (demo)",
            "create_variant": "always",
            "value_ids": [Command.create({"name": name}) for name in SIZES],
        }
    )
    template = env["product.template"].create(
        {
            **common,
            "name": SHIRT,
            "list_price": SHIRT_PRICE,
            "taxes_id": [Command.set(ppn.ids)],
            "attribute_line_ids": [
                Command.create({"attribute_id": size.id, "value_ids": [Command.set(size.value_ids.ids)]})
            ],
        }
    )
    for variant in template.product_variant_ids:
        variant.barcode = SIZES[variant.product_template_attribute_value_ids.name]
    soap = env["product.product"].create(
        {
            **common,
            "name": SOAP,
            "list_price": SOAP_PRICE,
            "barcode": SOAP_BARCODE,
            "taxes_id": [Command.set(ppn.ids)],
            "seller_ids": [Command.create({"partner_id": supplier.id, "price": SOAP_COST})],
        }
    )
    env["product.product"].create(
        {
            **common,
            "name": RICE,
            "list_price": RICE_PRICE,
            "uom_id": env.ref("uom.product_uom_kgm").id,
            "to_weight": True,
            "taxes_id": [Command.set(exempt.ids)],
        }
    )
    env["stock.warehouse.orderpoint"].create(
        {
            "product_id": soap.id,
            "warehouse_id": warehouses[0].id,
            "location_id": warehouses[0].lot_stock_id.id,
            "product_min_qty": SOAP_MIN,
            "product_max_qty": SOAP_MAX,
            "company_id": company.id,
        }
    )

    bank = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    # Plain bank method: the customer scans the printed QRIS sticker (DECISIONS 2026-12-16, as release1.py).
    qris_pm = env["pos.payment.method"].create(
        {"name": "QRIS (statis)", "type": "bank", "journal_id": bank.id, "company_id": company.id}
    )
    for warehouse in warehouses:  # CE: one cash method (and cash journal) per POS
        cash = env["account.journal"].create(
            {
                "name": f"Kas {warehouse.name}",
                "code": f"K{warehouse.code[-1]}",
                "type": "cash",
                "company_id": company.id,
            }
        )
        cash_pm = env["pos.payment.method"].create(
            {"name": "Tunai", "type": "cash", "journal_id": cash.id, "company_id": company.id}
        )
        env["pos.config"].create(
            {
                "name": SHOPS[warehouse.code][1],
                "company_id": company.id,
                "picking_type_id": warehouse.pos_type_id.id,
                "payment_method_ids": [Command.set((cash_pm | qris_pm).ids)],
            }
        )

    shirts = template.product_variant_ids
    env["loyalty.program"].create(
        {
            "name": PROMO,
            "program_type": "promotion",
            "trigger": "auto",
            "applies_on": "current",
            "company_id": company.id,
            "pos_ok": True,
            "rule_ids": [
                Command.create({"product_ids": [Command.set(shirts.ids)], "minimum_qty": 1, "reward_point_amount": 1})
            ],
            "reward_ids": [
                Command.create(
                    {
                        "reward_type": "discount",
                        "discount_mode": "percent",
                        "discount": PROMO_RATE * 100,
                        "discount_applicability": "specific",
                        "discount_product_ids": [Command.set(shirts.ids)],
                        "required_points": 1,
                    }
                )
            ],
        }
    )
    env["loyalty.program"].create(
        {
            "name": LOYALTY,
            "program_type": "loyalty",
            "trigger": "auto",
            "applies_on": "both",
            "company_id": company.id,
            "pos_ok": True,
            "rule_ids": [Command.create({"reward_point_mode": "money", "reward_point_amount": POINTS_PER_RUPIAH})],
            "reward_ids": [
                Command.create(
                    {
                        "reward_type": "discount",
                        "discount_mode": "per_order",
                        "discount": 10_000,
                        "required_points": 100,
                    }
                )
            ],
        }
    )
    return company


def purchase(env, company, today):
    shop1 = env["stock.warehouse"].search([("company_id", "=", company.id), ("code", "=", "TDA1")])
    orderpoint = env["stock.warehouse.orderpoint"].search([("warehouse_id", "=", shop1.id)])
    orderpoint.action_replenish()
    order = env["purchase.order"].search([("company_id", "=", company.id), ("state", "=", "draft")], limit=1)
    order.write(
        {
            "order_line": [
                Command.create(
                    {"product_id": shirt(env, company, size).id, "product_qty": SHIRT_QTY, "price_unit": SHIRT_COST}
                )
                for size in SIZES
            ]
            + [
                Command.create(
                    {
                        "product_id": find(env, "product.product", RICE, company).id,
                        "product_qty": RICE_QTY,
                        "price_unit": RICE_COST,
                    }
                )
            ]
        }
    )
    order.order_line.tax_ids = [Command.clear()]
    order.button_confirm()
    receipt = order.picking_ids
    for move in receipt.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    receipt.button_validate()
    order.action_create_invoice()
    bill = order.invoice_ids
    bill.write({"invoice_date": today, "ref": "Faktur grosir demo"})
    bill.action_post()


def transfer(env, company):
    shop1 = env["stock.warehouse"].search([("company_id", "=", company.id), ("code", "=", "TDA1")])
    shop2 = env["stock.warehouse"].search([("company_id", "=", company.id), ("code", "=", "TDA2")])
    products = {
        key: (shirt(env, company, key[0]) if key[0] in SIZES else find(env, "product.product", key[0], company))
        for key in TRANSFER
    }
    picking = env["stock.picking"].create(
        {
            "picking_type_id": shop1.int_type_id.id,
            "location_id": shop1.lot_stock_id.id,
            "location_dest_id": shop2.lot_stock_id.id,
            "origin": "Kirim stok ke cabang (demo)",
            "move_ids": [
                Command.create(
                    {
                        "product_id": products[key].id,
                        "product_uom_qty": qty,
                        "location_id": shop1.lot_stock_id.id,
                        "location_dest_id": shop2.lot_stock_id.id,
                    }
                )
                for key, qty in TRANSFER.items()
            ],
        }
    )
    picking.action_confirm()
    for move in picking.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    picking.button_validate()


def line(product, qty, price, **extra):
    taxes = product.taxes_id.compute_all(price, product.currency_id, qty, product=product)
    return {
        "product_id": product.id,
        "qty": qty,
        "price_unit": price,
        "price_subtotal": taxes["total_excluded"],
        "price_subtotal_incl": taxes["total_included"],
        "tax_ids": [Command.set(product.taxes_id.ids)],
        **extra,
    }


def sell(env, session, uuid, lines, method, partner=None, refund=False):
    total = sum(values["price_subtotal_incl"] for values in lines)
    untaxed = sum(values["price_subtotal"] for values in lines)
    pm = session.config_id.payment_method_ids.filtered(lambda p: p.name == method)
    env["pos.order"].sync_from_ui(
        [
            {
                "uuid": uuid,
                "name": f"Order {uuid}",
                "session_id": session.id,
                "company_id": session.config_id.company_id.id,
                "pricelist_id": session.config_id.pricelist_id.id,
                "partner_id": partner.id if partner else False,
                "user_id": env.uid,
                "date_order": fields.Datetime.to_string(fields.Datetime.now()),
                "amount_tax": total - untaxed,
                "amount_total": total,
                "amount_paid": total,
                "amount_return": 0,
                "is_refund": refund,
                "lines": [Command.create(values) for values in lines],
                "payment_ids": [
                    Command.create({"amount": total, "name": fields.Datetime.now(), "payment_method_id": pm.id})
                ],
            }
        ]
    )
    return env["pos.order"].search([("uuid", "=", uuid)])


def pos_sales(env, company):
    Product = env["product.product"]
    stamp = fields.Date.today().isoformat()
    shirt_s, shirt_m = shirt(env, company, "S"), shirt(env, company, "M")
    soap = Product.search([("barcode", "=", SOAP_BARCODE), ("company_id", "=", company.id)])  # scanned
    rice = find(env, "product.product", RICE, company)
    member = find(env, "res.partner", MEMBER, company)
    promo = find(env, "loyalty.program", PROMO, company)
    reward = promo.reward_ids[:1]
    sessions = {}
    for code, (_wh, config_name) in SHOPS.items():
        config = find(env, "pos.config", config_name, company)
        config.open_ui()
        sessions[code] = config.current_session_id
        sessions[code].set_opening_control(0, "Demo")

    # shop 1, member: T-shirt S with the promotion, 2 soaps, 0.75 kg rice from the scale; QRIS
    discount = -SHIRT_PRICE * PROMO_RATE
    reward_line = line(shirt_s, 1, discount, is_reward_line=True, reward_id=reward.id)
    reward_line["product_id"] = reward.discount_line_product_id.id
    lines = [line(shirt_s, 1, SHIRT_PRICE), reward_line, line(soap, 2, SOAP_PRICE), line(rice, 0.75, RICE_PRICE)]
    sell(env, sessions["TDA1"], f"toko-demo-{stamp}-1", lines, "QRIS (statis)", partner=member)
    # shop 1, walk-in: T-shirt M + soap, cash; then the soap comes back (refund)
    walk_in = sell(
        env,
        sessions["TDA1"],
        f"toko-demo-{stamp}-2",
        [line(shirt_m, 1, SHIRT_PRICE), line(soap, 1, SOAP_PRICE)],
        "Tunai",
    )
    soap_line = walk_in.lines.filtered(lambda line_: line_.product_id == soap)
    sell(
        env,
        sessions["TDA1"],
        f"toko-demo-{stamp}-3",
        [line(soap, -1, SOAP_PRICE, refunded_orderline_id=soap_line.id)],
        "Tunai",
        refund=True,
    )
    # shop 2: T-shirt S, QRIS
    sell(env, sessions["TDA2"], f"toko-demo-{stamp}-4", [line(shirt_s, 1, SHIRT_PRICE)], "QRIS (statis)")
    for session in sessions.values():
        payments = session.order_ids.payment_ids
        counted = {
            pm.id: sum(payments.filtered(lambda p, m=pm: p.payment_method_id == m).mapped("amount"))
            for pm in session.config_id.payment_method_ids
        }  # cashier counts exactly what was sold
        result = session.close_session_from_ui(counted)
        if result.get("status") is False:
            raise AssertionError(f"POS close refused: {result}")


def stock_count(env, company):
    shop1 = env["stock.warehouse"].search([("company_id", "=", company.id), ("code", "=", "TDA1")])
    soap = find(env, "product.product", SOAP, company)
    quant = env["stock.quant"].search([("product_id", "=", soap.id), ("location_id", "=", shop1.lot_stock_id.id)])
    quant.inventory_quantity = SOAP_COUNTED
    quant.action_apply_inventory()


def verify(env, company):
    currency = company.currency_id
    Product = env["product.product"]

    def same(a, b):
        return currency.compare_amounts(a, b) == 0

    shops = {wh.code: wh for wh in env["stock.warehouse"].search([("company_id", "=", company.id)])}
    configs = {code: find(env, "pos.config", SHOPS[code][1], company) for code in SHOPS}
    check(
        set(shops) == set(SHOPS) and all(configs[c].picking_type_id.warehouse_id == shops[c] for c in SHOPS),
        f"2 shops: {', '.join(f'{shops[c].name} → {configs[c].name}' for c in SHOPS)}",
    )
    shirt_s, shirt_m = shirt(env, company, "S"), shirt(env, company, "M")
    check(
        shirt_s.barcode == SIZES["S"] and shirt_m.barcode == SIZES["M"],
        f"variants {shirt_s.display_name} [{shirt_s.barcode}], {shirt_m.display_name} [{shirt_m.barcode}]",
    )
    soap = Product.search([("barcode", "=", SOAP_BARCODE), ("company_id", "=", company.id)])
    rice = find(env, "product.product", RICE, company)
    check(soap.name == SOAP, f"barcode {SOAP_BARCODE} scans to {soap.name}")
    check(rice.to_weight and rice.uom_id == env.ref("uom.product_uom_kgm"), f"{rice.name} weighed at the till (kg)")

    order = env["purchase.order"].search([("company_id", "=", company.id)], limit=1)
    soap_line = order.order_line.filtered(lambda line_: line_.product_id == soap)
    check(
        soap_line.product_qty == SOAP_MAX and soap_line.orderpoint_id,
        f"reordering rule (min {SOAP_MIN}, max {SOAP_MAX}) → {order.name} soap {soap_line.product_qty:g}",
    )
    purchase_total = SOAP_MAX * SOAP_COST + 2 * SHIRT_QTY * SHIRT_COST + RICE_QTY * RICE_COST
    bill = order.invoice_ids[:1]
    check(order.picking_ids[:1].state == "done", f"receipt {order.picking_ids[:1].name} done")
    check(
        bill.state == "posted" and same(bill.amount_total, purchase_total),
        f"vendor bill {bill.name} posted {bill.amount_total:,.0f}",
    )
    internal = env["stock.picking"].search(
        [
            ("picking_type_id", "=", shops["TDA1"].int_type_id.id),
            ("location_dest_id", "=", shops["TDA2"].lot_stock_id.id),
        ]
    )
    check(internal.state == "done", f"transfer {internal.name} to {shops['TDA2'].name} done")

    sessions = env["pos.session"].search([("config_id", "in", [c.id for c in configs.values()])])
    for session in sessions:
        posted = session.move_ids and all(move.state == "posted" for move in session.move_ids)
        check(session.state == "closed" and posted, f"POS session {session.name} closed + posted")
    orders = sessions.order_ids.sorted("id")
    member_order, walk_in, refund, shop2_order = orders
    ppn_rate = 0.11  # 12 % on DPP 11/12
    promo_price = SHIRT_PRICE * (1 - PROMO_RATE)
    taxed = promo_price + 2 * SOAP_PRICE
    rice_amount = 0.75 * RICE_PRICE
    reward_lines = member_order.lines.filtered("is_reward_line")
    check(
        same(sum(reward_lines.mapped("price_subtotal")), -SHIRT_PRICE * PROMO_RATE),
        f"POS {member_order.name}: {PROMO} {sum(reward_lines.mapped('price_subtotal')):,.0f}",
    )
    rice_line = member_order.lines.filtered(lambda line_: line_.product_id == rice)
    check(rice_line.qty == 0.75 and same(rice_line.price_subtotal, rice_amount), f"  rice 0.75 kg = {rice_amount:,.0f}")
    check(
        same(member_order.amount_total, taxed * (1 + ppn_rate) + rice_amount),
        f"  total {member_order.amount_total:,.0f} paid by {member_order.payment_ids.payment_method_id.name}",
    )
    card = env["loyalty.card"].search([("partner_id.name", "=", MEMBER), ("program_id.name", "=", LOYALTY)])
    points = int(member_order.amount_total * POINTS_PER_RUPIAH * 100) / 100
    check(card.points == points, f"  member {MEMBER}: {card.points:g} points ({LOYALTY})")
    check(refund.is_refund and same(refund.amount_total, -SOAP_PRICE * (1 + ppn_rate)), f"refund {refund.name}")
    check(
        shop2_order.config_id == configs["TDA2"] and shop2_order.payment_ids.payment_method_id.name == "QRIS (statis)",
        f"POS {shop2_order.name} at {configs['TDA2'].name} paid by QRIS (statis)",
    )

    def on_hand(product, code):
        return product.with_context(warehouse_id=shops[code].id).qty_available

    sold_s1, sold_s2 = 1, 1
    check(
        on_hand(shirt_s, "TDA1") == SHIRT_QTY - 4 - sold_s1,
        f"stock {shirt_s.display_name} shop 1 = {on_hand(shirt_s, 'TDA1'):g}",
    )
    check(
        on_hand(shirt_s, "TDA2") == 4 - sold_s2, f"stock {shirt_s.display_name} shop 2 = {on_hand(shirt_s, 'TDA2'):g}"
    )
    check(abs(on_hand(rice, "TDA1") - (RICE_QTY - 0.75)) < 1e-6, f"stock {rice.name} = {on_hand(rice, 'TDA1'):g} kg")
    check(
        on_hand(soap, "TDA1") == SOAP_COUNTED,
        f"stock count {soap.name} shop 1: system {SOAP_MAX - 20 - 2 - 1 + 1}, counted {SOAP_COUNTED} → applied",
    )

    day = member_order.date_order.date()
    recap = env["athera.retail.report"].ppn_digunggung(day.year, day.month, company.id)
    rows = {(row["shop"], row["trx_code"], row["good_service"]): row for row in recap["rows"]}
    shop1, shop2 = configs["TDA1"].name, configs["TDA2"].name
    expected = {
        (shop1, "Normal", "A"): taxed + SHIRT_PRICE + SOAP_PRICE - SOAP_PRICE,
        (shop1, "08", "A"): rice_amount,
        (shop2, "Normal", "A"): SHIRT_PRICE,
    }
    check(set(rows) == set(expected), f"PPN digunggung {recap['title']}: rows {sorted(rows)}")
    for key, base in expected.items():
        row = rows[key]
        check(
            row["base"] == round(base),
            f"  {key[0]} {row['lampiran']} {key[2]}: DPP {row['base']:,} · nilai lain {row['other_base']:,}"
            f" · PPN {row['vat']:,}",
        )
    check(not recap["warnings"], "  no warnings")
    xml = etree.fromstring(env["athera.retail.report"].ppn_digunggung_xml(day.year, day.month, company.id).encode())
    check(
        xml.tag == "RetailInvoiceBulk" and len(xml.findall("ListOfRetailInvoice/RetailInvoice")) == len(expected),
        f"  Coretax XML RetailInvoiceBulk, TIN {xml.findtext('TIN')}",
    )

    report = env["athera.l10n.id.report"]
    pl = report.profit_loss(str(date(day.year, 1, 1)), str(day), company.id)
    bs = report.balance_sheet(str(day), company.id)
    revenue, net = pl["totals"]["revenue"][0], pl["totals"]["net_profit"][0]
    sales = sum(expected.values())
    assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    cogs = 3 * SHIRT_COST + 2 * SOAP_COST + 0.75 * RICE_COST
    loss = (SOAP_MAX - 20 - 2 - 1 + 1 - SOAP_COUNTED) * SOAP_COST
    check(
        same(revenue, sales) and same(net, sales - cogs - loss),
        f"laba rugi: revenue {revenue:,.0f} − HPP {cogs:,.0f} − selisih opname {loss:,.0f} = net {net:,.0f}",
    )
    stock_value = sum(
        p.with_company(company).total_value
        for p in env["product.product"].search([("company_id", "=", company.id), ("is_storable", "=", True)])
    )
    stock_account = soap.categ_id.with_company(company).property_stock_valuation_account_id
    stock_account = stock_account or company.account_stock_valuation_id
    gl_stock = sum(
        env["account.move.line"]
        .search([("account_id", "=", stock_account.id), ("parent_state", "=", "posted")])
        .mapped("balance")
    )
    check(same(stock_value, gl_stock), f"stock valuation {stock_value:,.0f} = GL {stock_account.code} {gl_stock:,.0f}")
    check(same(assets, liab_equity), f"neraca balanced {assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in ("point_of_sale", "pos_loyalty", "purchase_stock", "athera_l10n_id_reports", "athera_retail"):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    today = fields.Date.context_today(env["res.users"])
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True))
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        purchase(env(su=True), company, today)
        transfer(env(su=True), company)
        pos_sales(env(su=True), company)
        stock_count(env(su=True), company)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

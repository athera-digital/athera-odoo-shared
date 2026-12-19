# Logistics (3PL warehousing) demo scenario (erp-product Phase 1 step 8.4, docs/LOGISTICS.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/logistics.py
#
# Needs: stock_fleet, stock_account, l10n_id_efaktur_coretax, athera_l10n_id_reports, athera_bank_statement_import,
# athera_bank_reconcile, athera_3pl installed.
# Creates the fictitious PKP company "Gudang Demo Athera" once (existing companies are not touched): one warehouse
# with pallet racks (storage category, putaway by package type), 2-step receipt and 3-step delivery; two customers
# who own their goods (SKUs with lots); inbound on pallets on the 1st of last month -> putaway; on the 15th a wave pick
# for both customers, pack, and dispatch on a truck (stock_fleet batch); a cycle count; daily snapshots; month-end
# billing -> invoices (code 04) + a freight-forwarding invoice (code 05) -> e-Faktur XML; payment with PPh 23 withheld
# -> bank import + match; stock statement; laba rugi + neraca (no customer stock on the balance sheet).
# Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check only.
import calendar
from datetime import date, datetime, time, timedelta

import pytz
from lxml import etree

from odoo import Command, fields

COMPANY = "Gudang Demo Athera"
WAREHOUSE, WH_CODE = "Gudang Demo Cikarang", "GDA"
RACKS = ["A-01", "A-02", "A-03", "A-04", "A-05", "A-06"]  # one pallet per bin
TZ = pytz.timezone("Asia/Jakarta")
# customer: (NPWP, products {name: (code, volume m³, lot)})
OWNER_A = "PT Distributor Pangan Contoh (demo)"
OWNER_B = "PT Elektronik Contoh (demo)"
OIL, SUGAR, TV = "Minyak Goreng 1L (demo)", "Gula Pasir 1kg (demo)", "TV LED 32in (demo)"
PRODUCTS = {  # name: (owner, default code, volume m³, lot)
    OIL: (OWNER_A, "A-MG1L", 0.0012, "MG-LOT-01"),
    SUGAR: (OWNER_A, "A-GP1K", 0.001, "GP-LOT-01"),
    TV: (OWNER_B, "B-TV32", 0.1, "TV-LOT-01"),
}
INBOUND = {  # owner: [(product, qty per pallet, pallets)]
    OWNER_A: [(OIL, 600, 2), (SUGAR, 800, 2)],
    OWNER_B: [(TV, 20, 1)],
}
OUTBOUND = {OWNER_A: [(OIL, 600)], OWNER_B: [(TV, 5)]}  # A ships one full pallet, B 5 units off its pallet
SUGAR_COUNTED = 799  # cycle count on one sugar pallet: one bag missing (the customer's loss, not ours)
OUT_DAY, COUNT_DAY = 15, 20
# contracts (rates IDR excl. tax)
PALLET_DAY, IN_PER_PALLET, OUT_PER_ORDER = 5_000, 25_000, 50_000
M3_DAY, MIN_MONTHLY, OUT_PER_UNIT = 12_000, 500_000, 2_000
FREIGHT = 2_000_000  # freight forwarding with freight charges, PPN besaran tertentu (code 05)
PPH23 = 0.02  # withheld by customer A on the service amount (DPP)
TRUCK = "B 9001 DMO (demo)"


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def period(today):
    """Last month: (first day, last day)."""
    last = today.replace(day=1) - timedelta(days=1)
    return last.replace(day=1), last


def at(day, hour=10):
    """Naive UTC datetime of ``hour`` o'clock WIB on ``day``."""
    return TZ.localize(datetime.combine(day, time(hour))).astimezone(pytz.utc).replace(tzinfo=None)


def setup(env, today):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Kawasan Industri Contoh Blok C-3 (fiktif)",
            "city": "Bekasi",
            "phone": "021000006",
            "vat": "0000000000000006",  # fictitious NPWP (16 digits), PKP
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    company.action_athera_create_ppn_bt_tax()
    env["res.config.settings"].create(
        {
            "group_stock_multi_locations": True,
            "group_stock_adv_location": True,
            "group_stock_tracking_lot": True,
            "group_stock_tracking_owner": True,
            "group_stock_production_lot": True,
            "group_stock_picking_batch": True,
        }
    ).execute()

    values = {"name": WAREHOUSE, "code": WH_CODE, "reception_steps": "two_steps", "delivery_steps": "pick_pack_ship"}
    warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    if warehouse:  # CE may create one for the company: reuse it
        warehouse.write(values)
    else:
        warehouse = env["stock.warehouse"].create({**values, "company_id": company.id})
    pallet = env["stock.package.type"].create({"name": "Palet (demo)", "company_id": company.id})
    category = env["stock.storage.category"].create(
        {
            "name": "Rak Palet (demo)",
            "company_id": company.id,
            "allow_new_product": "mixed",
            "package_capacity_ids": [Command.create({"package_type_id": pallet.id, "quantity": 1})],
        }
    )
    rack = env["stock.location"].create({"name": "Rak A", "location_id": warehouse.lot_stock_id.id})
    for name in RACKS:
        env["stock.location"].create({"name": name, "location_id": rack.id, "storage_category_id": category.id})
    env["stock.putaway.rule"].create(
        {
            "location_in_id": warehouse.lot_stock_id.id,
            "location_out_id": rack.id,
            "package_type_ids": [Command.set(pallet.ids)],
            "storage_category_id": category.id,
            "company_id": company.id,
        }
    )

    owners = {}
    for name, vat, city in ((OWNER_A, "0000000000000007", "Jakarta"), (OWNER_B, "0000000000000008", "Tangerang")):
        owners[name] = env["res.partner"].create(
            {
                "name": name,
                "company_id": company.id,
                "is_company": True,
                "country_id": env.ref("base.id").id,
                "street": "Jl. Pelanggan Gudang (fiktif)",
                "city": city,
                "vat": vat,
                "l10n_id_kode_transaksi": "04",
            }
        )
    for name, (owner, code, volume, _lot) in PRODUCTS.items():
        categ = env["product.category"].search([("name", "=", f"Barang {owner}")], limit=1)
        categ = categ or env["product.category"].create({"name": f"Barang {owner}"})  # SKUs grouped per customer
        env["product.product"].create(
            {
                "name": name,
                "default_code": code,
                "type": "consu",
                "is_storable": True,
                "tracking": "lot",
                "volume": volume,
                "categ_id": categ.id,
                "sale_ok": False,
                "purchase_ok": False,
                "company_id": company.id,
            }
        )

    ppn = env["account.chart.template"].with_company(company).ref("tax_ST4")
    service = {"type": "service", "purchase_ok": False, "company_id": company.id}
    svc = {
        name: env["product.product"].create({**service, "name": name, "taxes_id": [Command.set(ppn.ids)]})
        for name in ("Jasa Penyimpanan (demo)", "Jasa Bongkar Masuk (demo)", "Jasa Muat Keluar (demo)")
    }
    env["product.product"].create(
        {
            **service,
            "name": "Jasa Pengurusan Transportasi (demo)",
            "taxes_id": [Command.set(company.athera_ppn_bt_tax_id.ids)],
        }
    )
    start = period(today)[0]
    storage, inbound, outbound = svc.values()
    env["athera.3pl.contract"].create(
        [
            {
                "name": "KTR-GDA-001",
                "partner_id": owners[OWNER_A].id,
                "warehouse_id": warehouse.id,
                "date_start": start,
                "storage_basis": "pallet_day",
                "storage_rate": PALLET_DAY,
                "storage_product_id": storage.id,
                "handling_rate_ids": [
                    Command.create(
                        {"direction": "in", "basis": "pallet", "rate": IN_PER_PALLET, "product_id": inbound.id}
                    ),
                    Command.create(
                        {"direction": "out", "basis": "order", "rate": OUT_PER_ORDER, "product_id": outbound.id}
                    ),
                ],
            },
            {
                "name": "KTR-GDA-002",
                "partner_id": owners[OWNER_B].id,
                "warehouse_id": warehouse.id,
                "date_start": start,
                "storage_basis": "m3_day",
                "storage_rate": M3_DAY,
                "min_monthly_charge": MIN_MONTHLY,
                "storage_product_id": storage.id,
                "handling_rate_ids": [
                    Command.create(
                        {"direction": "out", "basis": "unit", "rate": OUT_PER_UNIT, "product_id": outbound.id}
                    ),
                ],
            },
        ]
    )

    brand = env["fleet.vehicle.model.brand"].create({"name": "Truk Contoh (demo)"})
    truck_category = env["fleet.vehicle.model.category"].create(
        {"name": "Truk Engkel (demo)", "weight_capacity": 4_000, "volume_capacity": 20}
    )
    model = env["fleet.vehicle.model"].create(
        {"name": "Engkel Box", "brand_id": brand.id, "category_id": truck_category.id}
    )
    driver = env["res.partner"].create({"name": "Sopir Demo", "company_id": company.id})
    env["fleet.vehicle"].create(
        {"model_id": model.id, "license_plate": TRUCK, "driver_id": driver.id, "company_id": company.id}
    )

    bank = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    bank_account = env["res.partner.bank"].create(
        {"account_number": "0000000006", "partner_id": company.partner_id.id, "company_id": company.id}
    )
    bank.bank_account_id = bank_account
    return company


def backdate(pickings, when):
    pickings.move_ids.write({"date": when})
    pickings.move_line_ids.write({"date": when})
    pickings.write({"date_done": when})


def inbound(env, company, day):
    warehouse = find(env, "stock.warehouse", WAREHOUSE, company)
    pallet = find(env, "stock.package.type", "Palet (demo)", company)
    supplier = env.ref("stock.stock_location_suppliers")
    receipts = env["stock.picking"]
    for owner_name, items in INBOUND.items():
        owner = find(env, "res.partner", owner_name, company)
        receipt = env["stock.picking"].create(
            {
                "picking_type_id": warehouse.in_type_id.id,
                "partner_id": owner.id,
                "owner_id": owner.id,
                "origin": f"ASN {owner_name}",
                "move_ids": [
                    Command.create(
                        {
                            "product_id": find(env, "product.product", product, company).id,
                            "product_uom_qty": qty * pallets,
                            "location_id": supplier.id,
                            "location_dest_id": warehouse.in_type_id.default_location_dest_id.id,
                            "restrict_partner_id": owner.id,
                        }
                    )
                    for product, qty, pallets in items
                ],
            }
        )
        receipt.action_confirm()
        for move, (product, qty, pallets) in zip(receipt.move_ids, items, strict=True):
            lot = PRODUCTS[product][3]
            move.move_line_ids.unlink()
            move.write(
                {
                    "move_line_ids": [
                        Command.create(
                            {
                                "product_id": move.product_id.id,
                                "quantity": qty,
                                "lot_name": lot,
                                "owner_id": owner.id,
                                "location_id": move.location_id.id,
                                "location_dest_id": move.location_dest_id.id,
                                "result_package_id": env["stock.package"]
                                .create({"package_type_id": pallet.id, "company_id": company.id})
                                .id,
                            }
                        )
                        for _ in range(pallets)
                    ]
                }
            )
        receipt.move_ids.picked = True
        receipt.button_validate()
        receipts |= receipt
    backdate(receipts, at(day, 9))
    putaways = receipts.move_ids.move_dest_ids.picking_id
    putaways.action_assign()
    putaways.move_ids.picked = True
    putaways.button_validate()
    backdate(putaways, at(day, 11))


def outbound(env, company, day):
    warehouse = find(env, "stock.warehouse", WAREHOUSE, company)
    customers = env.ref("stock.stock_location_customers")
    Procurement = env["stock.rule"].Procurement
    for owner_name, items in OUTBOUND.items():
        owner = find(env, "res.partner", owner_name, company)
        reference = env["stock.reference"].create({"name": f"DO {owner.name}"})
        env["stock.rule"].run(
            [
                Procurement(
                    find(env, "product.product", product, company),
                    qty,
                    env.ref("uom.product_uom_unit"),
                    customers,
                    reference.name,
                    f"DO {owner_name}",
                    company,
                    {"warehouse_id": warehouse, "reference_ids": reference, "partner_id": owner.id},
                )
                for product, qty in items
            ]
        )
        pickings = reference.move_ids.picking_id
        pickings.write({"owner_id": owner.id})
        pickings.move_ids.write({"restrict_partner_id": owner.id})
    owners = [find(env, "res.partner", name, company) for name in OUTBOUND]
    picks = env["stock.picking"].search(
        [("picking_type_id", "=", warehouse.pick_type_id.id), ("owner_id", "in", [o.id for o in owners])]
    )
    picks.action_assign()
    wave = picks.move_line_ids._add_to_wave(description=f"Wave {day.isoformat()}")
    wave = env["stock.picking.batch"].search([("is_wave", "=", True), ("company_id", "=", company.id)], limit=1)
    wave.action_confirm()
    wave.picking_ids.move_ids.picked = True
    wave.action_done()
    packs = picks.move_ids.move_dest_ids.picking_id
    packs.action_assign()
    packs.move_ids.picked = True
    packs.button_validate()
    ships = packs.move_ids.move_dest_ids.picking_id
    ships.action_assign()
    truck = env["fleet.vehicle"].search([("license_plate", "=", TRUCK), ("company_id", "=", company.id)])
    dispatch = env["stock.picking.batch"].create(
        {
            "description": f"Kirim {day.isoformat()} {TRUCK}",
            "picking_type_id": warehouse.out_type_id.id,
            "vehicle_id": truck.id,
            "company_id": company.id,
            "picking_ids": [Command.set(ships.ids)],
        }
    )
    dispatch.action_confirm()
    ships.move_ids.picked = True
    dispatch.action_done()
    backdate(picks, at(day, 9))
    backdate(packs, at(day, 10))
    backdate(ships, at(day, 13))


def cycle_count(env, company, day):
    sugar = find(env, "product.product", SUGAR, company)
    quant = env["stock.quant"].search(
        [("product_id", "=", sugar.id), ("location_id.usage", "=", "internal"), ("company_id", "=", company.id)],
        order="id",
        limit=1,
    )
    quant.inventory_quantity = SUGAR_COUNTED
    quant.action_apply_inventory()
    moves = env["stock.move"].search([("product_id", "=", sugar.id), ("is_inventory", "=", True)])
    moves.write({"date": at(day, 16)})
    moves.move_line_ids.write({"date": at(day, 16)})


def snapshots(env, company, first, last):
    contracts = env["athera.3pl.contract"].search([("company_id", "=", company.id)])
    day = first
    while day <= last:
        env["athera.3pl.snapshot"].take_snapshots(day, contracts)
        day += timedelta(days=1)


def billing(env, company, today):
    start, end = period(today)
    env["athera.3pl.billing"].run(start.year, start.month, company_id=company.id)
    invoices = env["athera.3pl.billing"].search([("company_id", "=", company.id)]).move_id
    invoices.write({"invoice_date": today})
    invoices.action_post()
    owner_b = find(env, "res.partner", OWNER_B, company)
    freight = env["account.move"].create(
        {
            "move_type": "out_invoice",
            "partner_id": owner_b.id,
            "invoice_date": today,
            "l10n_id_kode_transaksi": "05",
            "ref": "Ongkos angkut pengiriman TV (demo)",
            "invoice_line_ids": [
                Command.create(
                    {
                        "product_id": find(env, "product.product", "Jasa Pengurusan Transportasi (demo)", company).id,
                        "name": f"Pengurusan transportasi + ongkos angkut {TRUCK}, {start.strftime('%m/%Y')}",
                        "price_unit": FREIGHT,
                    }
                )
            ],
        }
    )
    freight.action_post()
    (invoices | freight).download_efaktur()


def payment(env, company, today):
    owner_a = find(env, "res.partner", OWNER_A, company)
    invoice = env["account.move"].search(
        [("partner_id", "=", owner_a.id), ("move_type", "=", "out_invoice"), ("state", "=", "posted")], limit=1
    )
    # The customer withholds PPh 23 and sends the bukti potong: book it against the receivable first
    # (Dr PPh 23 dibayar dimuka / Cr piutang), then the bank transfer matches the rest exactly.
    withheld = company.currency_id.round(invoice.amount_untaxed * PPH23)
    receivable = invoice.line_ids.filtered(lambda line: line.account_id.account_type == "asset_receivable")
    prepaid = env["account.chart.template"].with_company(company).ref("l10n_id_11510030")
    misc = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)
    label = f"Bukti potong PPh 23 {invoice.name}"
    entry = env["account.move"].create(
        {
            "move_type": "entry",
            "journal_id": misc.id,
            "date": today,
            "ref": label,
            "line_ids": [
                Command.create({"account_id": prepaid.id, "partner_id": owner_a.id, "name": label, "debit": withheld}),
                Command.create(
                    {
                        "account_id": receivable.account_id.id,
                        "partner_id": owner_a.id,
                        "name": label,
                        "credit": withheld,
                    }
                ),
            ],
        }
    )
    entry.action_post()
    (receivable | entry.line_ids.filtered(lambda line: line.account_id == receivable.account_id)).reconcile()

    amount = f"{invoice.amount_total - withheld:,.2f}"
    day = today.strftime("%d/%m/%Y")
    csv = f"Tanggal;Keterangan;Debet;Kredit;Saldo\n{day};TRSF {OWNER_A.upper()} {invoice.name};;{amount};{amount}\n"
    bank = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    lines = env["athera.bank.statement.import"]._import_file(bank, csv.encode(), f"mutasi-gda-{today}.csv")
    lines.action_athera_auto_match()


def verify(env, company):
    currency = company.currency_id

    def same(a, b):
        return currency.compare_amounts(a, b) == 0

    warehouse = find(env, "stock.warehouse", WAREHOUSE, company)
    contracts = env["athera.3pl.contract"].search([("company_id", "=", company.id)], order="name")
    start = contracts[0].date_start
    end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    days = (end - start).days + 1
    owner_a, owner_b = (find(env, "res.partner", name, company) for name in (OWNER_A, OWNER_B))
    check(
        warehouse.reception_steps == "two_steps" and warehouse.delivery_steps == "pick_pack_ship",
        f"warehouse {warehouse.name}: 2-step receipt, 3-step delivery (pick → pack → ship)",
    )

    receipts = env["stock.picking"].search([("picking_type_id", "=", warehouse.in_type_id.id)])
    check(
        len(receipts) == 2 and set(receipts.mapped("state")) == {"done"} and receipts.owner_id == owner_a | owner_b,
        f"receipts {', '.join(receipts.mapped('name'))} done, goods owned by the customers",
    )
    putaways = receipts.move_ids.move_dest_ids.picking_id
    racks = putaways.move_line_ids.location_dest_id
    pallets = putaways.move_line_ids.result_package_id
    check(
        putaways and set(putaways.mapped("state")) == {"done"} and len(racks) == len(pallets) == 5,
        f"putaway {', '.join(putaways.mapped('name'))}: 5 pallets → {', '.join(sorted(racks.mapped('name')))}",
    )
    check(
        all(rack.storage_category_id.name == "Rak Palet (demo)" for rack in racks),
        "  one pallet per bin (storage category Rak Palet)",
    )

    wave = env["stock.picking.batch"].search([("is_wave", "=", True), ("company_id", "=", company.id)])
    check(
        wave.state == "done" and wave.picking_ids.owner_id == owner_a | owner_b,
        f"wave pick {wave.name} for both customers done",
    )
    dispatch = env["stock.picking.batch"].search([("vehicle_id", "!=", False), ("company_id", "=", company.id)])
    check(
        dispatch.state == "done" and dispatch.picking_ids.picking_type_id == warehouse.out_type_id,
        f"dispatch {dispatch.name} on truck {dispatch.vehicle_id.license_plate} "
        f"(driver {dispatch.driver_id.name}, {dispatch.used_volume_percentage:.1f} % volume)",
    )

    def on_hand(product, owner):
        quants = env["stock.quant"].search(
            [
                ("product_id", "=", product.id),
                ("owner_id", "=", owner.id),
                ("location_id", "child_of", warehouse.view_location_id.id),
                ("location_id.usage", "=", "internal"),
            ]
        )
        return sum(quants.mapped("quantity"))

    oil, sugar, tv = (find(env, "product.product", name, company) for name in (OIL, SUGAR, TV))
    check(on_hand(oil, owner_a) == 600, f"stock {oil.name} (lot {PRODUCTS[OIL][3]}) = {on_hand(oil, owner_a):g}")
    check(on_hand(sugar, owner_a) == 1600 - 1, f"cycle count {sugar.name}: 1,600 → {on_hand(sugar, owner_a):,.0f}")
    check(on_hand(tv, owner_b) == 15, f"stock {tv.name} = {on_hand(tv, owner_b):g}")

    snaps = env["athera.3pl.snapshot"].search(  # the daily cron adds later days on a live database
        [("contract_id", "in", contracts.ids), ("date", ">=", start), ("date", "<=", end)]
    )
    check(len(snaps) == 2 * days, f"daily snapshots {start} .. {end}: {len(snaps)}")
    billings = env["athera.3pl.billing"].search([("contract_id", "in", contracts.ids)])
    invoices = {b.contract_id.partner_id: b.move_id for b in billings}
    pallet_days = 4 * (OUT_DAY - 1) + 3 * (days - OUT_DAY + 1)
    expected_a = pallet_days * PALLET_DAY + 4 * IN_PER_PALLET + OUT_PER_ORDER
    inv_a = invoices[owner_a]
    check(
        inv_a.state == "posted" and same(inv_a.amount_untaxed, expected_a),
        f"billing {inv_a.name} {OWNER_A}: {pallet_days} pallet-days × {PALLET_DAY:,} + in 4 pallets + out 1 order"
        f" = {inv_a.amount_untaxed:,.0f}",
    )
    m3_days = round(2.0 * (OUT_DAY - 1) + 1.5 * (days - OUT_DAY + 1), 2)
    storage_b = max(m3_days * M3_DAY, MIN_MONTHLY)
    inv_b = invoices[owner_b]
    check(
        inv_b.state == "posted" and same(inv_b.amount_untaxed, storage_b + 5 * OUT_PER_UNIT),
        f"billing {inv_b.name} {OWNER_B}: {m3_days:g} m³-days (min {MIN_MONTHLY:,}) + out 5 units"
        f" = {inv_b.amount_untaxed:,.0f}",
    )
    check(
        all(move.attachment_ids.filtered(lambda a: a.name.endswith(".xlsx")) for move in invoices.values()),
        "  XLSX detail attached to each billing invoice",
    )

    def efaktur(move):
        root = etree.fromstring(move.l10n_id_coretax_document._generate_efaktur_invoice())
        for invoice in root.iter("TaxInvoice"):
            if invoice.findtext("RefDesc") in (move.name, move.ref):
                return invoice
        return next(root.iter("TaxInvoice"))

    xml_a = efaktur(inv_a)
    check(
        xml_a.findtext("TrxCode") == "04" and same(inv_a.amount_tax, round(expected_a * 11 / 12 * 0.12)),
        f"e-Faktur {inv_a.name}: code 04, PPN {inv_a.amount_tax:,.0f} (12 % of DPP 11/12)",
    )
    freight = env["account.move"].search([("partner_id", "=", owner_b.id), ("l10n_id_kode_transaksi", "=", "05")])
    xml_f = efaktur(freight)
    vat = sum(float(line.findtext("VAT")) for line in xml_f.iter("GoodService"))
    check(
        xml_f.findtext("TrxCode") == "05"
        and same(freight.amount_tax, FREIGHT * 0.011)
        and same(vat, freight.amount_tax),
        f"e-Faktur {freight.name}: code 05 (PPN besaran tertentu), PPN {freight.amount_tax:,.0f} = 1.1 % of"
        f" {FREIGHT:,}, XML VAT {vat:,.0f}",
    )

    withheld = currency.round(inv_a.amount_untaxed * PPH23)
    st_line = env["account.bank.statement.line"].search([("company_id", "=", company.id)], limit=1)
    pph = env["account.move.line"].search(
        [("company_id", "=", company.id), ("account_id.code", "=", "11510030"), ("parent_state", "=", "posted")]
    )
    check(same(sum(pph.mapped("balance")), withheld), f"bukti potong PPh 23 {withheld:,.0f} (2 % of DPP) → 11510030")
    check(
        inv_a.payment_state in ("paid", "in_payment")
        and st_line.is_reconciled
        and same(st_line.amount, inv_a.amount_total - withheld),
        f"bank line {st_line.amount:,.0f} imported + matched, invoice {inv_a.name} paid",
    )

    statement = env["athera.3pl.report"].stock_statement(owner_a.id, start, end, warehouse.id, company.id)
    rows = {row["product"]: row for row in statement["rows"]}
    oil_row, sugar_row = rows[oil.display_name], rows[sugar.display_name]
    check(
        (oil_row["opening"], oil_row["qty_in"], oil_row["qty_out"], oil_row["closing"]) == (0, 1200, 600, 600)
        and (sugar_row["qty_in"], sugar_row["qty_out"], sugar_row["closing"]) == (1600, 1, 1599),
        f"stock statement {OWNER_A} {start}..{end}: oil in 1,200 out 600 closing 600; sugar in 1,600 out 1"
        f" closing 1,599 (lots {oil_row['lot']}, {sugar_row['lot']})",
    )

    today = fields.Date.context_today(env["res.users"])
    report = env["athera.l10n.id.report"]
    pl = report.profit_loss(str(date(today.year, 1, 1) if start.year == today.year else start), str(today), company.id)
    bs = report.balance_sheet(str(today), company.id)
    revenue = pl["totals"]["revenue"][0]
    sales = inv_a.amount_untaxed + inv_b.amount_untaxed + FREIGHT
    check(same(revenue, sales), f"laba rugi: revenue {revenue:,.0f} (storage, handling, freight)")
    assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    stock_account = oil.categ_id.with_company(company).property_stock_valuation_account_id
    stock_account = stock_account or company.account_stock_valuation_id
    gl_stock = sum(
        env["account.move.line"]
        .search([("account_id", "=", stock_account.id), ("parent_state", "=", "posted")])
        .mapped("balance")
    )
    owned = sum(p.with_company(company).total_value for p in oil | sugar | tv)
    check(
        same(owned, 0) and same(gl_stock, 0),
        f"customer stock not on the balance sheet (stock value {owned:,.0f}, GL {stock_account.code} {gl_stock:,.0f})",
    )
    check(same(assets, liab_equity), f"neraca balanced {assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in (
        "stock_fleet",
        "stock_account",
        "l10n_id_efaktur_coretax",
        "athera_l10n_id_reports",
        "athera_bank_statement_import",
        "athera_bank_reconcile",
        "athera_3pl",
    ):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    today = fields.Date.context_today(env["res.users"])
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True), today)
    env = env(context=dict(env.context, allowed_company_ids=[company.id], tz="Asia/Jakarta"))
    if created:
        su = env(su=True)
        first, last = period(today)
        inbound(su, company, first)
        snapshots(su, company, first, first.replace(day=OUT_DAY - 1))
        outbound(su, company, first.replace(day=OUT_DAY))
        snapshots(su, company, first.replace(day=OUT_DAY), first.replace(day=COUNT_DAY - 1))
        cycle_count(su, company, first.replace(day=COUNT_DAY))
        snapshots(su, company, first.replace(day=COUNT_DAY), last)
        billing(su, company, today)
        payment(su, company, today)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

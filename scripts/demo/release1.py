# Release-1 demo scenario (erp-product Phase 1 step 5), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/release1.py
#
# Needs: point_of_sale, l10n_id_pos, l10n_id_efaktur_coretax, athera_l10n_id_reports,
# athera_bank_statement_import, athera_bank_reconcile, athera_l10n_id_pph_final installed.
# Creates the fictitious company "PT Demo Athera" once (existing companies are not touched),
# then checks every step and prints "CHECK ok ..." lines. Run it again to re-check only.
# ATHERA_DEMO_MOCK_QRIS=1 (local check only): dynamic QRIS method with a mocked qris.online API;
# without it the POS gets "QRIS (statis)", a plain bank method (DECISIONS 2026-12-16).
import os
from datetime import date
from unittest.mock import patch

from lxml import etree

from odoo import Command, fields

COMPANY = "PT Demo Athera"
CUSTOMER = "CV Pelanggan Contoh (demo)"
MOCK_QRIS = os.environ.get("ATHERA_DEMO_MOCK_QRIS") == "1"
QRIS_CONTENT = (
    "00020101021226610014COM.QRIS.WWW0118936009141234567890021500000000000000003UMI5802ID5910DEMO6007JAKARTA6304ABCD"
)


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def setup(env, today):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh No. 1 (fiktif)",
            "city": "Jakarta",
            "phone": "021000000",
            "vat": "0000000000000001",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)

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
        }
    )

    env["res.partner"].create(
        {
            "name": CUSTOMER,
            "company_id": company.id,
            "is_company": True,
            "country_id": env.ref("base.id").id,
            "street": "Jl. Pelanggan No. 2 (fiktif)",
            "city": "Bandung",
            "vat": "0000000000000002",
            "l10n_id_kode_transaksi": "04",
        }
    )
    sale_tax = company.account_sale_tax_id
    env["product.product"].create(
        [
            {
                "name": "Jasa Implementasi ERP (demo)",
                "type": "service",
                "list_price": 10_000_000,
                "taxes_id": [Command.set(sale_tax.ids)],
                "company_id": company.id,
            },
            {
                "name": "Kopi Susu (demo)",
                "type": "consu",
                "list_price": 25_000,
                "available_in_pos": True,
                "taxes_id": [Command.set(sale_tax.ids)],
                "company_id": company.id,
            },
        ]
    )

    # Bank journal with the generic CSV layout of athera_bank_statement_import. QRIS: CE refuses a dynamic
    # QRIS method (`id_qr`) without a qris.online API key + MID, so demo_prod gets a plain bank method
    # "QRIS (statis)" (customer scans the printed QRIS sticker); the mocked local check uses `id_qr`.
    bank = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    bank_account = env["res.partner.bank"].create(
        {"account_number": "0000000001", "partner_id": company.partner_id.id, "company_id": company.id}
    )
    bank.write({"bank_account_id": bank_account.id})
    cash = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    cash_pm = env["pos.payment.method"].create(
        {"name": "Tunai", "type": "cash", "journal_id": cash.id, "company_id": company.id}
    )
    qris = {"name": "QRIS (statis)", "type": "bank", "journal_id": bank.id, "company_id": company.id}
    if MOCK_QRIS:
        company.qr_code = True
        bank_account.sudo().write({"l10n_id_qris_api_key": "demo", "l10n_id_qris_mid": "demo"})
        qris.update({"name": "QRIS", "payment_method_type": "bank_qr_code", "qr_code_method": "id_qr"})
    qris_pm = env["pos.payment.method"].create(qris)
    env["pos.config"].create(
        {"name": "Kasir Demo", "company_id": company.id, "payment_method_ids": [Command.set((cash_pm | qris_pm).ids)]}
    )
    return company


def invoice(env, company, today, label):
    partner = env["res.partner"].search([("name", "=", CUSTOMER), ("company_id", "=", company.id)], limit=1)
    product = env["product.product"].search(
        [("name", "=", "Jasa Implementasi ERP (demo)"), ("company_id", "=", company.id)], limit=1
    )
    move = env["account.move"].create(
        {
            "move_type": "out_invoice",
            "partner_id": partner.id,
            "invoice_date": today,
            "ref": label,
            "invoice_line_ids": [Command.create({"product_id": product.id, "quantity": 1})],
        }
    )
    move.action_post()
    return move


def scenario(env, company, today):
    """Sale with PPN -> e-Faktur, POS order paid by QRIS, bank import + reconcile."""
    first = invoice(env, company, today, "Demo e-Faktur")
    first.download_efaktur()
    second = invoice(env, company, today, "Demo transfer bank")

    config = env["pos.config"].search([("name", "=", "Kasir Demo"), ("company_id", "=", company.id)], limit=1)
    config.open_ui()
    session = config.current_session_id
    session.set_opening_control(0, "Demo")  # what the cashier's opening dialog does: names the session
    product = env["product.product"].search([("name", "=", "Kopi Susu (demo)"), ("company_id", "=", company.id)])
    taxes = product.taxes_id.compute_all(product.list_price, company.currency_id, 2)
    qris_pm = config.payment_method_ids.filtered(lambda pm: pm.name.startswith("QRIS"))
    uuid = f"demo-{today.isoformat()}-1"
    env["pos.order"].sync_from_ui(
        [
            {
                "uuid": uuid,
                "name": f"Order {uuid}",
                "session_id": session.id,
                "company_id": company.id,
                "pricelist_id": config.pricelist_id.id,
                "user_id": env.uid,
                "date_order": fields.Datetime.to_string(fields.Datetime.now()),
                "amount_tax": taxes["total_included"] - taxes["total_excluded"],
                "amount_total": taxes["total_included"],
                "amount_paid": taxes["total_included"],
                "amount_return": 0,
                "lines": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "qty": 2,
                            "price_unit": product.list_price,
                            "price_subtotal": taxes["total_excluded"],
                            "price_subtotal_incl": taxes["total_included"],
                            "tax_ids": [Command.set(product.taxes_id.ids)],
                        }
                    )
                ],
                "payment_ids": [
                    Command.create(
                        {
                            "amount": taxes["total_included"],
                            "name": fields.Datetime.now(),
                            "payment_method_id": qris_pm.id,
                        }
                    )
                ],
            }
        ]
    )
    result = session.close_session_from_ui()
    if result.get("status") is False:
        raise AssertionError(f"POS close refused: {result}")

    bank = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    day = today.strftime("%d/%m/%Y")
    amount = f"{second.amount_total:,.2f}"
    csv = (
        f"Tanggal;Keterangan;Debet;Kredit;Saldo\n{day};TRSF DARI {CUSTOMER.upper()} {second.name};;{amount};{amount}\n"
    ).encode()
    lines = env["athera.bank.statement.import"]._import_file(bank, csv, f"demo-mutasi-{today.isoformat()}.csv")
    lines.action_athera_auto_match()


def verify(env, company, today):
    moves = env["account.move"].search([("company_id", "=", company.id), ("move_type", "=", "out_invoice")])
    first = moves.filtered(lambda m: m.ref == "Demo e-Faktur")[:1]
    second = moves.filtered(lambda m: m.ref == "Demo transfer bank")[:1]
    check(first.amount_tax > 0, f"invoice {first.name} with PPN {first.amount_tax:,.0f}")
    document = first.l10n_id_coretax_document
    check(bool(document.attachment_id), f"e-Faktur document {document.name} has its XML attachment")
    xml = document._generate_efaktur_invoice()  # same content as the download, without touching the file
    root = etree.fromstring(xml)
    check(company.vat.encode() in xml, f"e-Faktur XML {document.attachment_id.name} <{root.tag}> with company NPWP")

    session = env["pos.session"].search([("company_id", "=", company.id)], order="id desc", limit=1)
    order = session.order_ids[:1]
    method = order.payment_ids.payment_method_id
    check(method.name.startswith("QRIS"), f"POS order {order.name} paid by {method.name}")
    posted = session.move_ids and all(move.state == "posted" for move in session.move_ids)
    check(session.state == "closed" and session.name != "/" and posted, f"POS session {session.name} closed")
    if MOCK_QRIS:
        response = {
            "status": "success",
            "data": {
                "qris_content": QRIS_CONTENT,
                "qris_request_date": "2026-12-16 10:00:00",
                "qris_invoiceid": "1",
                "qris_nmid": "ID0000000000001",
            },
        }
        with patch("odoo.addons.l10n_id.models.res_bank._l10n_id_make_qris_request", return_value=response):
            value = method.get_qr_code_value(50_000, "Demo QR", "", company.currency_id.id, False)
        check(value == QRIS_CONTENT, "QRIS QR payload (mocked qris.online)")

    check(second.payment_state in ("paid", "in_payment"), f"invoice {second.name} paid by imported bank line")
    statement_line = env["account.bank.statement.line"].search([("company_id", "=", company.id)], limit=1)
    check(statement_line.is_reconciled, "bank statement line reconciled")

    report = env["athera.l10n.id.report"]
    start = date(today.year, 1, 1)
    pl = report.profit_loss(str(start), str(today), company.id)
    bs = report.balance_sheet(str(today), company.id)
    net = pl["totals"]["net_profit"][0]
    assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(company.currency_id.compare_amounts(assets, liab_equity) == 0, f"neraca balanced {assets:,.0f}")
    check(net > 0, f"laba rugi {start}..{today}: revenue {pl['totals']['revenue'][0]:,.0f}, net {net:,.0f}")
    month_pl = report.profit_loss(str(today.replace(day=1)), str(today), company.id)
    revenue = month_pl["totals"]["revenue"][0]
    pph = env["athera.pph.final"].monthly(today.year, company.id)
    month = pph["months"][today.month - 1]
    check(
        company.currency_id.compare_amounts(month["tax"], company.currency_id.round(revenue * 0.005)) == 0,
        f"PPh Final {month['label']}: base {month['tax_base']:,.0f}, tax {month['tax']:,.0f}",
    )


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in (
        "point_of_sale",
        "l10n_id_pos",
        "l10n_id_efaktur_coretax",
        "athera_l10n_id_reports",
        "athera_bank_statement_import",
        "athera_bank_reconcile",
        "athera_l10n_id_pph_final",
    ):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    today = fields.Date.context_today(env["res.users"])
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True), today)  # as admin, sudo: CE keeps bank lines for hidden group_account_user
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        scenario(env(su=True), company, today)
    verify(env, company, today)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

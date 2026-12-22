# Corporate group consolidation demo (erp-product Phase 6 step C.3, docs/PHASE6.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/corporate_group.py
#
# Needs: l10n_id, athera_consolidation installed.
# Creates three fictitious PKP companies once (existing companies are not touched) and the consolidation group
# "Grup Demo Athera": the holding "PT Induk Grup Demo Athera" (Jakarta) owns 100 % of the trading company
# "PT Niaga Grup Demo Athera" and the IT services company "PT Jasa Grup Demo Athera". A user
# "konsolidasi.demo" (Konsolidasi / Pengguna, the three companies) without password. Dated relative to today
# (month 0 = four months ago):
# - capital paid in; the holding invests 1.5 billion in Niaga and 500 million in Jasa (= their capital);
# - Niaga sells goods to outside customers (3 invoices) and buys from an outside supplier; Jasa invoices two outside
#   clients;
# - every month the holding invoices a management fee to Niaga and Jasa, and Jasa invoices IT support to Niaga;
#   both sides book them (customer invoice / vendor bill with the other company's partner), all with PPN;
# - this month's management fee to Niaga is invoiced by the holding but not yet billed in Niaga: the
#   reconciliation report shows the difference;
# - the holding lends Jasa 200 million on accounts tagged *Inter-company*.
# Invoices are posted, never e-mailed. Then checks the consolidated trial balance, profit and loss, balance sheet,
# inter-company reconciliation, overview, XLSX and access, and prints "CHECK ok ..." lines. Run it again to re-check
# only.
from dateutil.relativedelta import relativedelta

from odoo import Command, fields

GROUP = "Grup Demo Athera"
PARENT, NIAGA, JASA = "PT Induk Grup Demo Athera", "PT Niaga Grup Demo Athera", "PT Jasa Grup Demo Athera"
COMPANIES = {
    PARENT: ("Jl. Contoh Korporat No. 31 (fiktif)", "Jakarta Selatan", "0000000000000031"),
    NIAGA: ("Jl. Contoh Korporat No. 32 (fiktif)", "Jakarta Utara", "0000000000000032"),
    JASA: ("Jl. Contoh Korporat No. 33 (fiktif)", "Bandung", "0000000000000033"),
}
CAPITAL = {PARENT: 3_000_000_000, NIAGA: 1_500_000_000, JASA: 500_000_000}
FEE = {NIAGA: 25_000_000, JASA: 10_000_000}  # management fee per month from the holding
IT_FEE = 15_000_000  # Jasa -> Niaga IT support per month
MONTHS = 4  # months 0..3 booked on both sides
NIAGA_SALES = (150_000_000, 175_000_000, 160_000_000)
NIAGA_PURCHASE = 300_000_000
JASA_SALES = (80_000_000, 95_000_000)
LOAN = 200_000_000
USER = ("konsolidasi.demo", "Pengguna Konsolidasi (demo)")
TOTAL = {  # untaxed amounts
    "external_revenue": sum(NIAGA_SALES) + sum(JASA_SALES),
    "fees": MONTHS * (FEE[NIAGA] + FEE[JASA] + IT_FEE),
}


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def account(env, company, account_type):
    return (
        env["account.account"]
        .with_company(company)
        .search([*env["account.account"]._check_company_domain(company), ("account_type", "=", account_type)], limit=1)
    )


def journal(env, company, journal_type):
    return env["account.journal"].search([("company_id", "=", company.id), ("type", "=", journal_type)], limit=1)


def setup_company(env, name):
    idr = env.ref("base.IDR")
    idr.active = True
    street, city, vat = COMPANIES[name]
    company = env["res.company"].create(
        {
            "name": name,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": street,
            "city": city,
            "vat": vat,  # fictitious NPWP (16 digits)
            "tz": "Asia/Jakarta",
        }
    )
    env.user.company_ids |= company
    cenv = env(context=dict(env.context, allowed_company_ids=[company.id]))
    cenv["account.chart.template"].try_loading("id", company=company, install_demo=False)
    return company


def entry(env, company, date, lines, ref):
    """Journal entry: ``lines`` = [(account, debit, credit, partner)]."""
    move = (
        env["account.move"]
        .with_company(company)
        .create(
            {
                "move_type": "entry",
                "date": date,
                "ref": ref,
                "journal_id": journal(env, company, "general").id,
                "line_ids": [
                    Command.create(
                        {"account_id": acc.id, "debit": debit, "credit": credit, "partner_id": partner.id, "name": ref}
                    )
                    for acc, debit, credit, partner in lines
                ],
            }
        )
    )
    move.action_post()
    return move


def invoice(env, company, move_type, partner, date, label, price, account_):
    """Posted customer invoice / vendor bill with the company's default PPN."""
    sale = move_type == "out_invoice"
    tax = company.account_sale_tax_id if sale else company.account_purchase_tax_id
    move = (
        env["account.move"]
        .with_company(company)
        .create(
            {
                "move_type": move_type,
                "partner_id": partner.id,
                "invoice_date": date,
                "date": date,
                "ref": None if sale else f"{label} {date:%m/%Y}",
                "journal_id": journal(env, company, "sale" if sale else "purchase").id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": f"{label} {date:%m/%Y}",
                            "quantity": 1,
                            "price_unit": price,
                            "account_id": account_.id,
                            "tax_ids": [Command.set(tax.ids)],
                        }
                    )
                ],
            }
        )
    )
    move.action_post()
    return move


def scenario(env, companies, today):
    parent, niaga, jasa = (companies[n] for n in (PARENT, NIAGA, JASA))
    start = today.replace(day=1) - relativedelta(months=MONTHS)
    acc = env["account.account"]
    investment = acc.with_company(parent).create(
        {"code": "12990031", "name": "Investasi pada Entitas Anak (demo)", "account_type": "asset_non_current"}
    )
    tag = env.ref("athera_consolidation.tag_intercompany")
    loan_receivable = acc.with_company(parent).create(
        {
            "code": "11990031",
            "name": "Piutang Antar Perusahaan (demo)",
            "account_type": "asset_current",
            "tag_ids": [Command.set(tag.ids)],
        }
    )
    loan_payable = acc.with_company(jasa).create(
        {
            "code": "21990033",
            "name": "Utang Antar Perusahaan (demo)",
            "account_type": "liability_current",
            "tag_ids": [Command.set(tag.ids)],
        }
    )
    no_partner = env["res.partner"]
    # Capital and investments
    for name, company in companies.items():
        bank = journal(env, company, "bank").default_account_id
        owner = no_partner if name == PARENT else parent.partner_id
        entry(
            env,
            company,
            start,
            [(bank, CAPITAL[name], 0, owner), (account(env, company, "equity"), 0, CAPITAL[name], owner)],
            "Setoran modal (demo)",
        )
    parent_bank = journal(env, parent, "bank").default_account_id
    for company in (niaga, jasa):
        entry(
            env,
            parent,
            start + relativedelta(days=1),
            [
                (investment, CAPITAL[company.name], 0, company.partner_id),
                (parent_bank, 0, CAPITAL[company.name], company.partner_id),
            ],
            f"Investasi pada {company.name} (demo)",
        )
    # Outside business
    customer = env["res.partner"].create({"name": "PT Pelanggan Luar Grup (demo)", "is_company": True})
    supplier = env["res.partner"].create({"name": "PT Pemasok Luar Grup (demo)", "is_company": True})
    for month, price in enumerate(NIAGA_SALES):
        invoice(
            env,
            niaga,
            "out_invoice",
            customer,
            start + relativedelta(months=month, days=9),
            "Penjualan barang",
            price,
            account(env, niaga, "income"),
        )
    invoice(
        env,
        niaga,
        "in_invoice",
        supplier,
        start + relativedelta(days=5),
        "Pembelian barang dagang",
        NIAGA_PURCHASE,
        account(env, niaga, "expense_direct_cost"),
    )
    for month, price in enumerate(JASA_SALES):
        invoice(
            env,
            jasa,
            "out_invoice",
            customer,
            start + relativedelta(months=month + 1, days=14),
            "Jasa implementasi TI",
            price,
            account(env, jasa, "income"),
        )
    # Inter-company, both sides booked
    for month in range(MONTHS):
        date = start + relativedelta(months=month, days=24)
        for company in (niaga, jasa):
            invoice(
                env,
                parent,
                "out_invoice",
                company.partner_id,
                date,
                "Management fee",
                FEE[company.name],
                account(env, parent, "income"),
            )
            invoice(
                env,
                company,
                "in_invoice",
                parent.partner_id,
                date,
                "Management fee",
                FEE[company.name],
                account(env, company, "expense"),
            )
        invoice(env, jasa, "out_invoice", niaga.partner_id, date, "Dukungan TI", IT_FEE, account(env, jasa, "income"))
        invoice(env, niaga, "in_invoice", jasa.partner_id, date, "Dukungan TI", IT_FEE, account(env, niaga, "expense"))
    # This month: the holding invoices Niaga, Niaga has not booked the bill yet
    invoice(
        env,
        parent,
        "out_invoice",
        niaga.partner_id,
        today,
        "Management fee",
        FEE[NIAGA],
        account(env, parent, "income"),
    )
    # Loan holding -> Jasa
    loan_date = start + relativedelta(months=1)
    entry(
        env,
        parent,
        loan_date,
        [(loan_receivable, LOAN, 0, jasa.partner_id), (parent_bank, 0, LOAN, jasa.partner_id)],
        "Pinjaman ke PT Jasa (demo)",
    )
    jasa_bank = journal(env, jasa, "bank").default_account_id
    entry(
        env,
        jasa,
        loan_date,
        [(jasa_bank, LOAN, 0, parent.partner_id), (loan_payable, 0, LOAN, parent.partner_id)],
        "Pinjaman dari PT Induk (demo)",
    )
    # Group and user
    group = env["athera.consolidation.group"].create(
        {
            "name": GROUP,
            "company_id": parent.id,
            "member_ids": [
                Command.create({"company_id": c.id, "investment_account_id": investment.id}) for c in (niaga, jasa)
            ],
        }
    )
    env["res.users"].with_context(no_reset_password=True).create(
        {
            "login": USER[0],
            "name": USER[1],
            "company_id": parent.id,
            "company_ids": [Command.set([c.id for c in companies.values()])],
            "group_ids": [Command.set([env.ref("base.group_user").id, env.ref("athera_consolidation.group_user").id])],
        }
    )
    return group


def verify(env, companies, group, today):
    parent, niaga, jasa = (companies[n] for n in (PARENT, NIAGA, JASA))
    start = today.replace(day=1) - relativedelta(months=MONTHS)
    user = env["res.users"].search([("login", "=", USER[0])])
    report = env["athera.consolidation.report"].with_user(user)
    check(len(group.member_ids) == 3 and group.company_id == parent, f"{GROUP}: holding + 2 subsidiaries")
    check(
        all(c.account_sale_tax_id and c.vat for c in companies.values()),
        "all three companies PKP with NPWP and a PPN sales tax",
    )
    check(
        env["athera.consolidation.group"].with_user(user).search([("name", "=", GROUP)]) == group,
        f"{USER[0]} sees the group (all three companies allowed)",
    )

    tb = report.trial_balance(group.id, start, today)
    check(
        tb["totals"] == [0.0] * 6,
        "trial balance: every column (3 members, Eliminasi, Penyesuaian, Konsolidasi) balances",
    )
    labels = [c["label"] for c in tb["columns"]]
    check(labels[0] == PARENT and labels[-3:] == ["Eliminasi", "Penyesuaian", "Konsolidasi"], f"columns {labels}")
    inv_code = group.member_ids.filtered(lambda m: not m.is_parent)[0].investment_account_id.with_company(parent).code
    inv = next(r for r in tb["rows"] if r["code"] == inv_code)["amounts"]
    check(inv[0] == 2_000_000_000 and inv[-1] == 0, "investment 2,000,000,000 eliminated against subsidiary capital")
    check(not any(r["code"] == "INV-SELISIH" for r in tb["rows"]), "no investment elimination difference")
    loans = [r for r in tb["rows"] if r["code"] in ("11990031", "21990033")]
    check(
        len(loans) == 2 and all(r["amounts"][-1] == 0 for r in loans), "inter-company loan (tagged accounts) eliminated"
    )

    moves = env["account.move"].search(
        [("company_id", "in", [c.id for c in companies.values()]), ("move_type", "in", ("out_invoice", "in_invoice"))]
    )
    check(
        all(m.state == "posted" and not m.is_move_sent for m in moves),
        f"{len(moves)} invoices / bills posted, none e-mailed",
    )

    pl = report.profit_loss(group.id, start, today)
    rev = pl["totals"]["revenue"]
    check(rev[-1] == TOTAL["external_revenue"], f"consolidated revenue {rev[-1]:,.0f} = outside sales only")
    ic_revenue = TOTAL["fees"] + FEE[NIAGA]
    check(rev[3] == -ic_revenue, f"revenue eliminated {-rev[3]:,.0f} (fees, IT support, this month's unbilled fee)")
    opex = pl["totals"]["operating_expense"]
    check(
        opex[3] == -TOTAL["fees"] and opex[-1] == 0,
        "inter-company expenses fully eliminated (no other opex in the demo)",
    )
    net = pl["totals"]["net_profit"]
    check(
        net[-1] == sum(net[:3]),
        f"consolidated net profit {net[-1]:,.0f} = sum of member profits (no margin left in stock)",
    )
    check(
        pl["totals"]["other_expense"][-1] == -FEE[NIAGA],
        "unbilled fee stays visible on Selisih antar perusahaan (laba rugi)",
    )
    check(len(pl["warnings"]) == 1, "P&L warning: inter-company revenue and expenses do not match")

    bs = report.balance_sheet(group.id, today)
    t = bs["totals"]
    check(
        all(a == b for a, b in zip(t["total_assets"], t["total_liabilities_equity"], strict=True)),
        "balance sheet balances in every column",
    )
    ar_ap = sum(
        m.amount_total
        for m in moves.filtered(
            lambda m: (
                m.partner_id.commercial_partner_id in (niaga | jasa | parent).partner_id
                and m.move_type == "out_invoice"
            )
        )
    )
    check(
        t["total_assets"][3] == -(ar_ap + 2_000_000_000 + LOAN),
        f"assets eliminated {-t['total_assets'][3]:,.0f} (inter-company receivables incl. PPN, investments, loan)",
    )
    equity = next(line for line in bs["lines"] if line["label"] == "Total Ekuitas")["amounts"]
    check(
        equity[-1] == CAPITAL[PARENT] + net[-1],
        f"consolidated equity {equity[-1]:,.0f} = holding capital + group profit",
    )
    check(len(bs["warnings"]) == 2, "balance sheet warnings: inter-company P&L and receivable / payable differences")

    ic = report.intercompany(group.id, start, today)["rows"]
    diff = {(r["company_b"], r["side"]): r["difference"] for r in ic if r["company_a"] == PARENT}
    unbilled = moves.filtered(
        lambda m: m.company_id == parent and m.invoice_date == today and m.partner_id == niaga.partner_id
    )
    check(
        diff[(NIAGA, "pl")] == -FEE[NIAGA],
        f"reconciliation {PARENT} / {NIAGA}: revenue / expenses differ {FEE[NIAGA]:,.0f}",
    )
    check(
        diff[(NIAGA, "balance")] == unbilled.amount_total,
        f"reconciliation {PARENT} / {NIAGA}: receivable / payable differ {unbilled.amount_total:,.0f} (incl. PPN)",
    )
    check(
        diff[(JASA, "pl")] == 0 and diff[(JASA, "balance")] == 0,
        f"reconciliation {PARENT} / {JASA}: matched (fees + loan)",
    )
    niaga_jasa = [r for r in ic if {r["company_a"], r["company_b"]} == {NIAGA, JASA}]
    check(
        len(niaga_jasa) == 2 and all(r["difference"] == 0 for r in niaga_jasa),
        f"reconciliation {NIAGA} / {JASA}: IT support matched",
    )

    [figures] = group.with_user(user).overview_figures()
    check(
        figures["mismatch_total"] == FEE[NIAGA] + unbilled.amount_total,
        f"overview: inter-company differences {figures['mismatch_total']:,.0f}",
    )
    wizard = (
        env["athera.consolidation.report.wizard"]
        .with_user(user)
        .create({"group_id": group.id, "report": "balance_sheet", "date_from": start, "date_to": today})
    )
    wizard.action_xlsx()
    check(bool(wizard.xlsx_file), f"XLSX {wizard.xlsx_name}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin, context=dict(env.context, tz="Asia/Jakarta"))
    for name in ("l10n_id", "athera_consolidation"):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    today = fields.Date.context_today(env["res.users"])
    group = env["athera.consolidation.group"].search([("name", "=", GROUP)], limit=1)
    created = not group
    if created:
        senv = env(su=True)
        companies = {name: setup_company(senv, name) for name in COMPANIES}
        senv = senv(context=dict(senv.context, allowed_company_ids=[c.id for c in companies.values()]))
        group = scenario(senv, companies, today)
    companies = {m.company_id.name: m.company_id for m in group.member_ids}
    env = env(context=dict(env.context, allowed_company_ids=[c.id for c in companies.values()]))
    verify(env, companies, group, today)
    env.cr.commit()
    print(f"DEMO ok group {group.name} (id {group.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

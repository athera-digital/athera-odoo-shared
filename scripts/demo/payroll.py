# Payroll demo scenario (erp-product Phase 5 step B6.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/payroll.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_l10n_id_payroll, athera_payroll_holidays (hr_holidays) installed.
# Creates the fictitious company "Konveksi Demo Athera" once (existing companies are not touched): a garment workshop
# in Jakarta, JKK risk class 2, UMP DKI 2026 as BPJS Kesehatan floor, PPh 21 DTP on (garment KLU, PMK 105/2025).
# Six employees (fixed pay year 2026):
# - Rina, director, K/1, 25,000,000 + fixed allowance 5,000,000, gross-up, no overtime pay;
# - Ani, finance admin, TK/0, 9,000,000 + transport/meals 600,000, DTP; has a user (sees only her own payslips);
# - Budi, head of production, K/2, 12,000,000 + fixed allowance 1,500,000; overtime in November;
# - Citra, tailor, TK/0, 6,000,000, joined 1-7-2026; 2 days unpaid leave and a 500,000 cash advance in November;
# - Dodi, daily worker, 250,000 / day;
# - Eko, tailor, TK/1, 6,500,000, leaves 20-11-2026 (yearly calculation in his last month).
# Runs: January-October confirmed and paid; November with bonus, overtime, unpaid leave, cash advance, leaver,
# transfer file, Coretax withholding export, paid; Christmas THR (holiday 25-12-2026) confirmed and paid;
# December computed only (Pasal 17 yearly recalculation, waiting for the manager). A payroll officer user without
# password. Paid-in capital 1,500,000,000 on 1-1-2026. Then checks every step and prints "CHECK ok ..." lines.
# Run it again to re-check only.
import csv
import io
from datetime import date, datetime

from odoo import Command, fields
from odoo.exceptions import AccessError

COMPANY = "Konveksi Demo Athera"
YEAR = 2026
OFFICER = ("konveksi.hr.demo", "Staf HR Konveksi (demo)")
EMPLOYEE_USER = ("konveksi.ani.demo", "Ani Lestari (demo)")
UMP = 5_729_876
CAPITAL = 1_500_000_000  # paid-in capital on 1-1-2026, so the bank never goes negative
CHRISTMAS = date(YEAR, 12, 25)
EMPLOYEES = {
    "RINA": dict(name="Rina Wijaya (demo)", dept="Kantor", job="Direktur", wage=25_000_000, start=date(2024, 3, 1),
                 marital="married", children=1, religion="kristen", fixed=5_000_000,
                 extra={"athera_tax_method": "grossup", "athera_no_overtime": True}),
    "ANI": dict(name="Ani Lestari (demo)", dept="Kantor", job="Admin Keuangan", wage=9_000_000, start=date(2025, 1, 6),
                religion="islam", other=600_000),
    "BUDI": dict(name="Budi Santoso (demo)", dept="Produksi", job="Kepala Produksi", wage=12_000_000,
                 start=date(2023, 8, 1), marital="married", children=2, religion="kristen", fixed=1_500_000),
    "CITRA": dict(name="Citra Maharani (demo)", dept="Produksi", job="Penjahit", wage=6_000_000,
                  start=date(YEAR, 7, 1), religion="kristen"),
    "DODI": dict(name="Dodi Pratama (demo)", dept="Produksi", job="Pekerja Harian", wage=0, start=date(2025, 4, 1),
                 religion="islam", daily=250_000),
    "EKO": dict(name="Eko Saputra (demo)", dept="Produksi", job="Penjahit", wage=6_500_000, start=date(2025, 2, 1),
                children=1, religion="islam", extra={"contract_date_end": date(YEAR, 11, 20)}),
}  # fmt: skip
BONUS_ANI, KASBON_CITRA = 2_000_000, 500_000
OVERTIME_BUDI = ((date(YEAR, 11, 5), 3), (date(YEAR, 11, 7), 5))  # Thursday workday, Saturday rest day
UNPAID_CITRA = (date(YEAR, 11, 11), date(YEAR, 11, 12))  # Wednesday + Thursday


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def ref(env, name):
    return env.ref(f"athera_l10n_id_payroll.{name}")


def employee(env, company, key):
    return env["hr.employee"].search([("name", "=", EMPLOYEES[key]["name"]), ("company_id", "=", company.id)])


def amount(slip, code):
    return sum(slip.line_ids.filtered(lambda line: line.code == code).mapped("amount"))


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Konveksi No. 12 (fiktif)",
            "city": "Jakarta Timur",
            "phone": "021000012",
            "vat": "0000000000000012",  # fictitious NPWP (16 digits)
            "tz": "Asia/Jakarta",
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    company.write({"athera_jkk_class": "2", "athera_bpjs_kes_floor": UMP, "athera_pph21_dtp": True})
    company._athera_id_payroll_setup()
    bank_journal = env["account.journal"].search([("type", "=", "bank"), ("company_id", "=", company.id)], limit=1)
    capital = env["account.account"].search([("code", "=", "31100020"), ("company_ids", "in", company.id)], limit=1)
    opening = env["account.move"].create(
        {
            "journal_id": env["account.journal"]
            .search([("type", "=", "general"), ("company_id", "=", company.id)], limit=1)
            .id,
            "date": date(YEAR, 1, 1),
            "ref": "Setoran modal (demo)",
            "line_ids": [
                Command.create({"account_id": bank_journal.default_account_id.id, "debit": CAPITAL}),
                Command.create({"account_id": capital.id, "credit": CAPITAL}),
            ],
        }
    )
    opening.action_post()
    calendar = company.resource_calendar_id
    env["resource.calendar.leaves"].create(
        {
            "name": "Hari Raya Natal",
            "calendar_id": calendar.id,
            "company_id": company.id,
            "date_from": datetime(YEAR, 12, 24, 17, 0),  # 25-12 00:00-23:59 Asia/Jakarta, in UTC
            "date_to": datetime(YEAR, 12, 25, 16, 59),
        }
    )
    depts = {
        name: env["hr.department"].create({"name": name, "company_id": company.id}) for name in ("Kantor", "Produksi")
    }
    nik = 3175000000000100
    for n, data in enumerate(EMPLOYEES.values(), 1):
        job = env["hr.job"].create({"name": data["job"], "company_id": company.id})
        vals = {
            "name": data["name"],
            "company_id": company.id,
            "department_id": depts[data["dept"]].id,
            "job_id": job.id,
            "wage": data["wage"],
            "contract_date_start": data["start"],
            "date_version": data["start"],
            "marital": data.get("marital", "single"),
            "children": data.get("children", 0),
            "identification_id": str(nik + n),
            "athera_religion": data["religion"],
            "athera_structure_id": ref(env, "structure_daily" if data.get("daily") else "structure_monthly").id,
            "resource_calendar_id": calendar.id,
            "tz": "Asia/Jakarta",
        }
        if data.get("daily"):
            vals.update(athera_tax_category="nonpermanent_daily", athera_daily_wage=data["daily"])
        allowances = [
            Command.create({"component_id": ref(env, component).id, "amount": data[key]})
            for key, component in (("fixed", "component_t_tetap"), ("other", "component_t_tidak_tetap"))
            if data.get(key)
        ]
        if allowances:
            vals["athera_allowance_ids"] = allowances
        vals.update(data.get("extra", {}))
        emp = env["hr.employee"].create(vals)
        account = env["res.partner.bank"].create(
            {
                "partner_id": emp.work_contact_id.id,
                "account_number": f"9990001{n:03d}",  # fictitious account numbers
                "bank_name": "Bank Contoh (demo)",
                "company_id": company.id,
            }
        )
        emp.bank_account_ids = [Command.link(account.id)]
    Users = env["res.users"].with_context(no_reset_password=True)
    Users.create(
        {
            "login": OFFICER[0],
            "name": OFFICER[1],
            "company_id": company.id,
            "company_ids": [Command.set(company.ids)],
            "group_ids": [Command.set([env.ref("base.group_user").id, env.ref("athera_payroll.group_officer").id])],
        }
    )
    ani_user = Users.create(
        {
            "login": EMPLOYEE_USER[0],
            "name": EMPLOYEE_USER[1],
            "company_id": company.id,
            "company_ids": [Command.set(company.ids)],
            "group_ids": [Command.set([env.ref("base.group_user").id])],
        }
    )
    employee(env, company, "ANI").user_id = ani_user
    return company


def pay(env, run):
    # The scenario runs in one transaction: refresh planner statistics (ANALYZE counts this transaction's own rows),
    # else the CE payment/reconciliation queries get nested-loop plans over "empty" tables and take minutes each.
    env.flush_all()
    env.cr.execute("ANALYZE account_move, account_move_line, account_partial_reconcile, account_payment")
    lines = run.slip_ids.filtered(lambda s: s.stage == "confirmed").payable_line_id.filtered(
        lambda line: not line.reconciled
    )
    bank = env["account.journal"].search([("type", "=", "bank"), ("company_id", "=", run.company_id.id)], limit=1)
    env["account.payment.register"].with_context(active_model="account.move.line", active_ids=lines.ids).create(
        {"journal_id": bank.id, "payment_date": run.payment_date}
    )._create_payments()


def scenario(env, company):
    Run = env["athera.payroll.run"]
    for month in range(1, 11):
        run = Run.create({"company_id": company.id, "date_from": date(YEAR, month, 1)})
        run.action_compute()
        run.action_confirm()
        pay(env, run)
    # November: unpaid leave approved beforehand, then inputs and overtime on the payslips
    unpaid = env["hr.work.entry.type"].search([("code", "=", "DEMO_UNPAID")], limit=1) or env[
        "hr.work.entry.type"
    ].create({"name": "Cuti tidak dibayar (demo)", "code": "DEMO_UNPAID", "unpaid": True, "requires_allocation": False})
    leave = (
        env["hr.leave"]
        .with_context(leave_skip_state_check=True)
        .create(
            {
                "employee_id": employee(env, company, "CITRA").id,
                "work_entry_type_id": unpaid.id,
                "request_date_from": UNPAID_CITRA[0],
                "request_date_to": UNPAID_CITRA[1],
            }
        )
    )
    if leave.state != "validate":  # leave types without approval are validated on create
        leave.write({"state": "validate"})
    nov = Run.create({"company_id": company.id, "date_from": date(YEAR, 11, 1)})
    nov.action_generate()
    slip = {
        key: nov.slip_ids.filtered(lambda s, k=key: s.employee_id == employee(env, company, k)) for key in EMPLOYEES
    }
    slip["ANI"].input_ids = [Command.create({"component_id": ref(env, "component_bonus").id, "amount": BONUS_ANI})]
    slip["CITRA"].input_ids = [
        Command.create({"component_id": ref(env, "component_kasbon").id, "amount": KASBON_CITRA})
    ]
    slip["BUDI"].athera_overtime_ids = [Command.create({"date": d, "hours": h}) for d, h in OVERTIME_BUDI]
    nov.action_compute()
    nov.action_confirm()
    nov.action_transfer_file()
    nov.action_export_withholding()
    pay(env, nov)
    # Christmas THR, paid 7 days before the holiday
    wizard = env["athera.thr.wizard"].create(
        {"company_id": company.id, "holiday_date": CHRISTMAS, "religion": "kristen"}
    )
    thr = Run.browse(wizard.action_create()["res_id"])
    thr.action_compute()
    thr.action_confirm()
    pay(env, thr)
    # December: computed, the manager confirms after review
    Run.create({"company_id": company.id, "date_from": date(YEAR, 12, 1)}).action_compute()


def verify(env, company):
    Run = env["athera.payroll.run"]
    Rate = env["athera.payroll.rate"]
    runs = Run.search([("company_id", "=", company.id)], order="date_from, id")
    monthly = runs.filtered(lambda r: r.run_type == "monthly")
    paid = monthly.filtered(lambda r: r.date_from.month <= 11)
    check(len(paid) == 11 and set(paid.mapped("state")) == {"paid"}, "January-November runs confirmed and paid")
    for run in runs.filtered("move_id"):
        move = run.move_id
        if move.state != "posted" or company.currency_id.compare_amounts(
            sum(move.line_ids.mapped("debit")), sum(move.line_ids.mapped("credit"))
        ):
            raise AssertionError(f"{run.name}: entry not posted or not balanced")
        payable = move.line_ids.filtered(lambda line: line.account_id == company.athera_payroll_payable_account_id)
        if company.currency_id.compare_amounts(-sum(payable.mapped("balance")), run.net):
            raise AssertionError(f"{run.name}: salary payable differs from net pay")
    check(True, f"{len(runs.filtered('move_id'))} run entries posted, balanced, salary payable = net pay")

    nov = paid.filtered(lambda r: r.date_from.month == 11)
    slip = {
        key: nov.slip_ids.filtered(lambda s, k=key: s.employee_id == employee(env, company, k)) for key in EMPLOYEES
    }
    check(len(nov.slip_ids) == 6, "November: 6 payslips (Eko still employed until the 20th)")

    ani = slip["ANI"]
    ter = Rate._bracket_rate("ter_a", ani.athera_tax_gross, nov.date_from)
    check(amount(ani, "BONUS") == BONUS_ANI, f"Ani: bonus {BONUS_ANI:,} in gross {ani.gross:,.0f}")
    check(
        ani.athera_ter_rate == ter and amount(ani, "PPH21") == round(ani.athera_tax_gross * ter / 100),
        f"Ani: PPh 21 TER A {ter} % of {ani.athera_tax_gross:,.0f} = {amount(ani, 'PPH21'):,.0f}",
    )
    check(
        amount(ani, "DTP") == amount(ani, "PPH21") > 0,
        f"Ani: PPh 21 borne by the government (DTP) {amount(ani, 'DTP'):,.0f} paid with the wage",
    )

    rina = slip["RINA"]
    check(
        amount(rina, "TUNJ_PPH") == amount(rina, "PPH21") > 0 and not amount(rina, "DTP"),
        f"Rina: gross-up tax allowance = PPh 21 {amount(rina, 'PPH21'):,.0f}, no DTP (over the cap)",
    )
    check(amount(rina, "KES_ER") == 480_000, "Rina: BPJS Kesehatan company 4 % capped at 12,000,000 = 480,000")
    check(amount(rina, "JP_ER") == round(11_086_300 * 0.02), "Rina: JP company 2 % capped at 11,086,300")

    budi = slip["BUDI"]
    by_date = {o.date: o for o in budi.athera_overtime_ids}
    work, rest = by_date[OVERTIME_BUDI[0][0]], by_date[OVERTIME_BUDI[1][0]]
    hourly = (12_000_000 + 1_500_000) / 173
    check(
        (work.day_type, work.multiplied_hours, rest.day_type, rest.multiplied_hours) == ("workday", 5.5, "rest", 10),
        "Budi: overtime 3 h workday = 5.5 h, 5 h Saturday (5-day week) = 10 h",
    )
    check(
        work.amount == round(hourly * 5.5) and rest.amount == round(hourly * 10)
        and amount(budi, "LEMBUR") == work.amount + rest.amount,
        f"Budi: overtime pay {amount(budi, 'LEMBUR'):,.0f} at 1/173 of wage + fixed allowance",
    )  # fmt: skip

    citra = slip["CITRA"]
    check(citra._athera_worked("UNPAID") == 2, "Citra: 2 approved unpaid leave days on the payslip")
    check(
        abs(amount(citra, "UNPAID") - 6_000_000 * 2 / 21) <= 1 and amount(citra, "KASBON") == KASBON_CITRA,
        f"Citra: unpaid leave {amount(citra, 'UNPAID'):,.0f} (2/21 of wage), cash advance {KASBON_CITRA:,} deducted",
    )

    dodi = slip["DODI"]
    check(
        amount(dodi, "DAILY") == 250_000 * 21 and not amount(dodi, "PPH21"),
        "Dodi: 21 days × 250,000, no PPh 21 (daily gross under 450,000)",
    )

    eko = slip["EKO"]
    check(
        eko.athera_tax_annual and amount(eko, "PPH21") == eko.athera_year_tax - eko.athera_year_withheld,
        f"Eko leaves 20-11: yearly PPh 21 {eko.athera_year_tax:,.0f} − withheld {eko.athera_year_withheld:,.0f}"
        f" = {amount(eko, 'PPH21'):,.0f}",
    )

    pph = nov.move_id.line_ids.filtered(lambda line: line.account_id.code == "21210010")
    due = sum(amount(s, "PPH21") for s in nov.slip_ids) - sum(amount(s, "DTP") for s in nov.slip_ids)
    check(-sum(pph.mapped("balance")) == due, f"November entry: PPh 21 payable {due:,.0f} (net of DTP)")

    attachment = env["ir.attachment"].search(
        [("res_model", "=", "athera.payroll.run"), ("res_id", "=", nov.id), ("name", "like", "transfer-")], limit=1
    )
    rows = list(csv.reader(io.StringIO(attachment.raw.decode("utf-8-sig")), delimiter=";"))
    check(
        len(rows) - 1 == len(nov.slip_ids.filtered(lambda s: s.net > 0)) and all(r[2] for r in rows[1:]),
        f"transfer file: {len(rows) - 1} rows with bank account numbers",
    )
    check(all(nov.slip_ids.mapped("athera_bupot_exported")), "November withholding exported for Coretax")
    check(set(nov.slip_ids.mapped("state")) == {"paid"}, "November payslips paid by bank payments")

    thr = runs.filtered(lambda r: r.run_type == "thr")
    expected = {"RINA": 30_000_000, "BUDI": 13_500_000, "CITRA": 6_000_000 * 5 / 12}
    got = {
        k: amount(thr.slip_ids.filtered(lambda s, k=k: s.employee_id == employee(env, company, k)), "THR")
        for k in expected
    }
    check(
        thr.state == "paid" and set(thr.slip_ids.employee_id.mapped("name")) == {EMPLOYEES[k]["name"] for k in expected}
        and got == expected,
        "Christmas THR paid: Rina 30,000,000, Budi 13,500,000, Citra 2,500,000 (5 of 12 months)",
    )  # fmt: skip
    check(thr.payment_date == date(YEAR, 12, 18) and not thr.athera_thr_late, "THR paid 7 days before Christmas")

    dec = monthly.filtered(lambda r: r.date_from.month == 12)
    check(dec.state == "computed" and not dec.move_id, "December run computed, waiting for the manager")
    yearly = dec.slip_ids.filtered(lambda s: s.athera_tax_annual)
    for s in yearly:
        if amount(s, "PPH21") != s.athera_year_tax - s.athera_year_withheld:
            raise AssertionError(f"{s.employee_id.name}: December PPh 21 is not yearly tax − withheld")
    check(
        yearly.employee_id == (dec.slip_ids.employee_id - employee(env, company, "DODI")),
        f"December: Pasal 17 yearly recalculation for {len(yearly)} permanent employees",
    )
    dc = dec.slip_ids.filtered(lambda s: s.employee_id == employee(env, company, "CITRA"))
    check(dc.athera_year_biaya_jabatan <= 500_000 * 6, "Citra (joined July): biaya jabatan at most 500,000 × 6 months")

    officer = env["res.users"].search([("login", "=", OFFICER[0])])
    try:
        dec.with_user(officer).action_confirm()
        refused = False
    except AccessError:
        refused = True
    check(refused and dec.state == "computed", "the payroll officer cannot confirm (post) the run")
    for model, types in (
        ("athera.payroll.run", ("list", "form", "kanban")),
        ("athera.payslip", ("list", "form", "pivot", "graph", "search")),
    ):
        for view_type in types:
            env[model].with_user(officer).get_view(view_type=view_type)
        check(True, f"{model}: views {', '.join(types)} load for the officer")

    ani_user = env["res.users"].search([("login", "=", EMPLOYEE_USER[0])])
    own = env["athera.payslip"].with_user(ani_user).search([])
    check(
        own.employee_id == employee(env, company, "ANI") and set(own.mapped("state")) <= {"confirmed", "paid"}
        and len(own) == 11,
        "Ani's user sees only her 11 confirmed payslips (not December's draft)",
    )  # fmt: skip
    html, _type = env["ir.actions.report"]._render_qweb_html("athera_payroll.action_report_payslip", nov.slip_ids.ids)
    check(EMPLOYEES["BUDI"]["name"].encode() in html, "November payslips render")

    Overview = env["athera.payroll.overview"]
    overview = Overview.search(Overview.action_open()["domain"]).filtered(lambda o: o.company_id == company)
    figures = overview.overview_figures()[0] if overview else {}
    check(bool(figures) and figures.get("pph21") is not None, f"overview figures: {figures}")

    report = env["athera.l10n.id.report"]
    bs = report.balance_sheet(str(fields.Date.context_today(env["res.users"])), company.id)
    total_assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(company.currency_id.compare_amounts(total_assets, liab_equity) == 0, f"neraca balanced {total_assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin, context=dict(env.context, tz="Asia/Jakarta"))
    for name in ("l10n_id", "athera_l10n_id_reports", "athera_l10n_id_payroll", "athera_payroll_holidays"):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    admin.group_ids |= env.ref("athera_payroll.group_manager") | env.ref("hr.group_hr_manager")
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True))
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        scenario(env, company)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell

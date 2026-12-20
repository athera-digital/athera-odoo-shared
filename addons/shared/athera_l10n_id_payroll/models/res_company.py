from odoo import Command, fields, models

ADVANCE_ACCOUNT = "11210060"  # not in the l10n_id chart: created on setup

ACCOUNTS = {
    "BASIC": ("61100010", False),
    "UNPAID": (False, "61100010"),
    "T_TETAP": ("61100010", False),
    "T_TIDAK_TETAP": ("61100020", False),
    "DAILY": ("61100010", False),
    "LEMBUR": ("61100010", False),
    "BONUS": ("61100020", False),
    "THR": ("61100020", False),
    "TUNJ_PPH": ("61100050", False),
    "JHT_ER": ("61100060", "25110020"),
    "JKK_ER": ("61100060", "25110020"),
    "JKM_ER": ("61100060", "25110020"),
    "JP_ER": ("61100060", "25110020"),
    "KES_ER": ("61100060", "25110110"),
    "JHT_EE": (False, "25110020"),
    "JP_EE": (False, "25110020"),
    "KES_EE": (False, "25110110"),
    "PPH21": (False, "21210010"),
    "DTP": ("21210010", False),
    "ZAKAT": (False, "21100013"),
    "KASBON": (False, ADVANCE_ACCOUNT),
}


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_jkk_class = fields.Selection(
        [
            ("1", "Very low (0.24 %)"),
            ("2", "Low (0.54 %)"),
            ("3", "Medium (0.89 %)"),
            ("4", "High (1.27 %)"),
            ("5", "Very high (1.74 %)"),
        ],
        string="JKK Risk Class",
        default="1",
    )
    athera_bpjs_kes_floor = fields.Monetary(
        string="Regional Minimum Wage (UMP/UMK)", help="Lowest wage base of BPJS Kesehatan."
    )
    athera_pph21_dtp = fields.Boolean(
        string="PPh 21 Borne by the Government (DTP)",
        help="Tick when the company's business line (KLU) is covered by the DTP regulation in force.",
    )

    def _athera_id_payroll_setup(self):
        """Indonesian chart accounts on the payroll components, salary payable and journal."""
        Account = self.env["account.account"].sudo()
        Component = self.env["athera.payroll.component"].sudo()
        for company in self:

            def account(code, company=company):
                return code and Account.with_company(company).search(
                    [("code", "=", code), *Account._check_company_domain(company)], limit=1
                )

            if company.chart_template == "id" and not account(ADVANCE_ACCOUNT):
                Account.create(
                    {
                        "code": ADVANCE_ACCOUNT,
                        "name": self.env._("Employee Cash Advances"),
                        "account_type": "asset_current",
                        "company_ids": [Command.set(company.ids)],
                    }
                )
            for code, (debit, credit) in ACCOUNTS.items():
                component = Component.search([("code", "=", code), ("company_id", "in", [company.id, False])], limit=1)
                if not component:
                    continue
                vals = {}
                if account(debit):
                    vals["debit_account_id"] = account(debit).id
                if account(credit):
                    vals["credit_account_id"] = account(credit).id
                component.with_company(company).write(vals)
            payable = account("21100040")
            if payable and not company.athera_payroll_payable_account_id:
                company.sudo().athera_payroll_payable_account_id = payable

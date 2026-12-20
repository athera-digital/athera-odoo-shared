import math
import re

from dateutil.relativedelta import relativedelta

from odoo import fields, models
from odoo.exceptions import UserError

LIVE = ("computed", "confirmed", "paid")


def floor(amount):
    return float(math.floor(amount + 1e-6))


class AtheraPayslip(models.Model):
    _inherit = "athera.payslip"

    athera_overtime_ids = fields.One2many("athera.payslip.overtime", "slip_id", string="Overtime")
    athera_tax_gross = fields.Monetary(string="PPh 21 Gross", readonly=True)
    athera_ter_rate = fields.Float(string="TER Rate (%)", digits=(16, 2), readonly=True)
    athera_tax_annual = fields.Boolean(string="Yearly Calculation", readonly=True)
    athera_year_gross = fields.Monetary(readonly=True)
    athera_year_biaya_jabatan = fields.Monetary(string="Year Biaya Jabatan", readonly=True)
    athera_year_deductible = fields.Monetary(string="Year Pension / Zakat", readonly=True)
    athera_year_ptkp = fields.Monetary(string="PTKP", readonly=True)
    athera_year_pkp = fields.Monetary(string="PKP", readonly=True)
    athera_year_tax = fields.Monetary(string="Year PPh 21", readonly=True)
    athera_year_withheld = fields.Monetary(string="PPh 21 Withheld Before", readonly=True)
    athera_ptkp = fields.Char(string="PTKP Status", readonly=True)
    athera_bupot_exported = fields.Boolean(string="Withholding Exported", readonly=True, copy=False)

    def _athera_rounding(self):
        if self.currency_id.name == "IDR":
            return 1.0
        return super()._athera_rounding()

    def _athera_rate(self):
        return self.env["athera.payroll.rate"]

    # --------------------------------------------------------------- dispatch
    def _athera_compute_system(self, component, ctx):
        code = component.system_code
        handler = getattr(self, f"_athera_id_{code}", None)
        if handler is None:
            return super()._athera_compute_system(component, ctx)
        return handler(component, ctx)

    # ------------------------------------------------------------------ gross
    def _athera_component(self, vals):
        return self.env["athera.payroll.component"].browse(vals["component_id"])

    def _athera_ctx_tax_gross(self, ctx):
        total = 0.0
        for vals in ctx["lines"].values():
            component = self._athera_component(vals)
            if not component.taxable:
                continue
            sign = -1 if vals["kind"] == "deduction" else 1
            if vals["kind"] in ("earning", "company", "deduction"):
                total += sign * vals["amount"]
        return total

    def _athera_ctx_sum(self, ctx, flag, kind):
        return sum(
            vals["amount"]
            for vals in ctx["lines"].values()
            if vals["kind"] == kind and self._athera_component(vals)[flag]
        )

    def _athera_slip_tax_gross(self):
        total = 0.0
        for line in self.line_ids.filtered("taxable"):
            total += -line.amount if line.kind == "deduction" else line.amount
        return total

    def _athera_others(self, date_from, date_to):
        """Other live payslips of the employee in the company and period."""
        return self.search(
            [
                ("id", "!=", self._origin.id or 0),
                ("employee_id", "=", self.employee_id.id),
                ("company_id", "=", self.company_id.id),
                ("state", "in", LIVE),
                ("date_from", ">=", date_from),
                ("date_from", "<=", date_to),
            ]
        )

    def _athera_pph_line_sum(self, slips):
        return sum(slips.line_ids.filtered(lambda line: line.code == "PPH21").mapped("amount"))

    # ------------------------------------------------------------------ PPh 21
    def _athera_check_nik(self):
        version = self.version_id.sudo()
        nik = re.sub(r"\D", "", self.employee_id.sudo().identification_id or "")
        if len(nik) != 16 and not version.athera_nik_invalid:
            raise UserError(
                self.env._(
                    "%(name)s needs a 16-digit NIK (Identification No), or tick 'NIK Not Validated'.",
                    name=self.employee_id.name,
                )
            )

    def _athera_is_last_period(self, version):
        if version.athera_tax_category != "permanent":
            return False
        if self.date_to.month == 12:
            return True
        end = version.contract_date_end
        return bool(end and self.date_from <= end <= self.date_to)

    def _athera_pph21_due(self, ctx, extra=0.0, record=False):
        """PPh 21 of this payslip given the lines so far (+ extra tax allowance)."""
        version = ctx["version"].sudo()
        Rate = self._athera_rate()
        day = self.date_to
        current = self._athera_ctx_tax_gross(ctx) + extra
        factor = Rate._param("no_nik_factor", day) / 100.0 if version.athera_nik_invalid else 1.0
        info = {"athera_ptkp": dict(version._fields["athera_ptkp"].selection).get(version.athera_ptkp)}
        if version.athera_tax_category == "nonpermanent_daily":
            days = max(self._athera_worked("CONTRACT") - self._athera_worked("UNPAID"), 1)
            daily = current / days
            if daily > Rate._param("ter_daily_max", day):
                raise UserError(
                    self.env._(
                        "%(name)s earns more than the daily TER limit per day: not supported, use a monthly category.",
                        name=self.employee_id.name,
                    )
                )
            rate = Rate._bracket_rate("ter_daily", daily, day)
            tax = floor(current * rate / 100.0 * factor)
            info.update(athera_tax_gross=current, athera_ter_rate=rate, athera_tax_annual=False)
        elif self._athera_is_last_period(version):
            tax, year_info = self._athera_pph21_year(ctx, current, factor, version)
            info.update(year_info, athera_tax_gross=current, athera_ter_rate=0.0, athera_tax_annual=True)
        else:
            month_start = self.date_from.replace(day=1)
            others = self._athera_others(month_start, month_start + relativedelta(day=31))
            month_gross = current + sum(slip._athera_slip_tax_gross() for slip in others)
            rate = Rate._bracket_rate(version._athera_ter_table(), month_gross, day)
            tax = floor(month_gross * rate / 100.0 * factor) - self._athera_pph_line_sum(others)
            info.update(athera_tax_gross=current, athera_ter_rate=rate, athera_tax_annual=False)
        if record:
            self.write(info)
        return tax

    def _athera_pph21_year(self, ctx, current, factor, version):
        Rate = self._athera_rate()
        day = self.date_to
        year_start = self.date_to.replace(month=1, day=1)
        others = self._athera_others(year_start, self.date_to)
        gross = current + sum(slip._athera_slip_tax_gross() for slip in others)
        deductible = self._athera_ctx_sum(ctx, "tax_deductible", "deduction") + sum(
            others.line_ids.filtered(lambda line: line.tax_deductible and line.kind == "deduction").mapped("amount")
        )
        months = len({slip.date_from.month for slip in others} | {self.date_from.month})
        biaya = min(
            gross * Rate._param("biaya_jabatan_rate", day) / 100.0,
            Rate._param("biaya_jabatan_month", day) * months,
        )
        status = version.athera_ptkp or "TK0"
        ptkp = Rate._param("ptkp_self", day) + int(status[-1]) * Rate._param("ptkp_dependant", day)
        if status.startswith("K"):
            ptkp += Rate._param("ptkp_married", day)
        neto = gross - biaya - deductible
        pkp = max(math.floor(max(neto - ptkp, 0) / 1000.0) * 1000.0, 0.0)
        year_tax = floor(Rate._progressive("pasal17", pkp, day) * factor)
        withheld = self._athera_pph_line_sum(others)
        info = {
            "athera_year_gross": gross,
            "athera_year_biaya_jabatan": biaya,
            "athera_year_deductible": deductible,
            "athera_year_ptkp": ptkp,
            "athera_year_pkp": pkp,
            "athera_year_tax": year_tax,
            "athera_year_withheld": withheld,
        }
        return year_tax - withheld, info

    def _athera_id_pph21(self, component, ctx):
        self._athera_check_nik()
        return self._athera_pph21_due(ctx, record=True)

    def _athera_id_tax_allowance(self, component, ctx):
        """Gross-up: allowance = the tax on the gross including the allowance."""
        if ctx["version"].sudo().athera_tax_method != "grossup":
            return 0.0
        self._athera_check_nik()
        allowance, seen = 0.0, set()
        for _step in range(50):
            tax = max(self._athera_pph21_due(ctx, extra=allowance), 0.0)
            if tax == allowance or tax in seen:
                allowance = max(tax, allowance)
                break
            seen.add(tax)
            allowance = tax
        return allowance

    def _athera_id_dtp(self, component, ctx):
        """PPh 21 borne by the government, paid in cash to the employee (PMK 105/2025 while in force)."""
        if not self.company_id.athera_pph21_dtp:
            return 0.0
        Rate = self._athera_rate()
        version = ctx["version"].sudo()
        tax = ctx["lines"].get("PPH21", {}).get("amount", 0.0)
        if tax <= 0:
            return 0.0
        if version.athera_tax_category == "nonpermanent_daily":
            cap = Rate._param("dtp_cap_day", self.date_to, default=0.0)
            return tax if cap and version.athera_daily_wage <= cap else 0.0
        cap = Rate._param("dtp_cap_month", self.date_to, default=0.0)
        if not cap:
            return 0.0
        year_start = self.date_to.replace(month=1, day=1)
        first = self._athera_others(year_start, self.date_to).filtered(lambda s: s.run_type == "monthly")
        first = first.sorted("date_from")[:1]
        if first and first.date_from < self.date_from:
            fixed_lines = first.line_ids.filtered(
                lambda line: line.kind == "earning" and line.component_id.fixed_allowance
            )
            fixed = sum(fixed_lines.mapped("amount"))
        else:
            fixed = self._athera_ctx_sum(ctx, "fixed_allowance", "earning")
        return tax if fixed <= cap else 0.0

    # -------------------------------------------------------------------- BPJS
    def _athera_bpjs_base(self, ctx):
        return self._athera_ctx_sum(ctx, "bpjs_base", "earning")

    def _athera_bpjs(self, key, ctx, base_kind="plain"):
        version = ctx["version"].sudo()
        Rate = self._athera_rate()
        day = self.date_to
        base = self._athera_bpjs_base(ctx)
        if base_kind == "jp":
            if not (version.athera_bpjs_tk and version.athera_bpjs_jp):
                return 0.0
            base = min(base, Rate._param("jp_cap", day))
        elif base_kind == "kes":
            if not version.athera_bpjs_kes:
                return 0.0
            base = min(max(base, self.company_id.athera_bpjs_kes_floor or 0.0), Rate._param("kes_cap", day))
        elif not version.athera_bpjs_tk:
            return 0.0
        return base * Rate._param(key, day) / 100.0

    def _athera_id_jht_er(self, component, ctx):
        return self._athera_bpjs("jht_er", ctx)

    def _athera_id_jht_ee(self, component, ctx):
        return self._athera_bpjs("jht_ee", ctx)

    def _athera_id_jkm_er(self, component, ctx):
        return self._athera_bpjs("jkm_er", ctx)

    def _athera_id_jkk_er(self, component, ctx):
        return self._athera_bpjs(f"jkk_{self.company_id.athera_jkk_class or '1'}", ctx)

    def _athera_id_jp_er(self, component, ctx):
        return self._athera_bpjs("jp_er", ctx, "jp")

    def _athera_id_jp_ee(self, component, ctx):
        return self._athera_bpjs("jp_ee", ctx, "jp")

    def _athera_id_kes_er(self, component, ctx):
        return self._athera_bpjs("kes_er", ctx, "kes")

    def _athera_id_kes_ee(self, component, ctx):
        version = ctx["version"].sudo()
        own = self._athera_bpjs("kes_ee", ctx, "kes")
        if not own:
            return 0.0
        extra = self._athera_bpjs("kes_extra", ctx, "kes") * (version.athera_kes_extra_members or 0)
        return own + extra

    # ------------------------------------------------- daily wage, overtime, THR
    def _athera_id_daily_wage(self, component, ctx):
        days = self._athera_worked("CONTRACT") - self._athera_worked("UNPAID")
        vals = self._athera_line_vals(component, ctx["version"].sudo().athera_daily_wage * days, ctx, quantity=days)
        return vals

    def _athera_id_overtime(self, component, ctx):
        version = ctx["version"].sudo()
        if version.athera_no_overtime or not self.athera_overtime_ids:
            return 0.0
        hours = sum(self.athera_overtime_ids.mapped("hours"))
        return self._athera_line_vals(component, sum(self.athera_overtime_ids.mapped("amount")), ctx, quantity=hours)

    def _athera_thr_months(self, version, holiday):
        start = version.contract_date_start
        if not start or start > holiday:
            return 0
        delta = relativedelta(holiday, start)
        return delta.years * 12 + delta.months

    def _athera_id_thr(self, component, ctx):
        holiday = self.run_id.athera_holiday_date
        if not holiday:
            raise UserError(self.env._("A holiday allowance run needs the holiday date."))
        version = self.employee_id._get_version(holiday).sudo() or ctx["version"].sudo()
        months = self._athera_thr_months(version, holiday)
        base = version._athera_fixed_pay()
        if months < 1:
            return 0.0
        amount = base if months >= 12 else base * months / 12.0
        return self._athera_line_vals(component, amount, ctx, quantity=min(months, 12))

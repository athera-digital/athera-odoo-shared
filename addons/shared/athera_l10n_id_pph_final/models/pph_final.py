import calendar
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .res_company import TAXPAYER_TYPES

RATE = 0.005  # PP 55/2022 Pasal 56 ayat (2), unchanged by PP 20/2026
EXEMPTION = 500_000_000  # individuals only, per tax year (PP 55/2022 Pasal 60 ayat (2))
CAP = 4_800_000_000  # gross turnover per tax year (PP 20/2026)
COOPERATIVE_YEARS = 4  # tax years from the year registered
MONTHS = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]


class AtheraPphFinal(models.AbstractModel):
    """PPh Final UMKM 0.5 % per month from posted ``income`` journal items.

    Public methods are the API, over JSON-2 like the GL/TB
    (``POST /json/2/athera.pph.final/monthly``). Rules and sources:
    ``docs/modules/athera_l10n_id_pph_final/``.
    """

    _name = "athera.pph.final"
    _description = "Athera PPh Final UMKM"

    def _year(self, year):
        try:
            year = int(year)
        except (TypeError, ValueError):
            year = 0
        if not 2000 <= year <= 2100:
            raise UserError(_("Give a tax year between 2000 and 2100."))
        return year

    def _turnover_by_month(self, company, year):
        """``{month: credit - debit}`` of posted ``income`` lines in ``year``."""
        groups = (
            self.env["account.move.line"]
            .with_company(company)
            ._read_group(
                [
                    ("company_id", "=", company.id),
                    ("parent_state", "=", "posted"),
                    ("account_id.account_type", "=", "income"),
                    ("date", ">=", date(year, 1, 1)),
                    ("date", "<=", date(year, 12, 31)),
                ],
                ["date:month"],
                ["balance:sum"],
            )
        )
        return {month.month: -balance for month, balance in groups}

    def _outside_turnover(self, company, year):
        record = (
            self.env["athera.pph.final.year"]
            .with_company(company)
            .search([("company_id", "=", company.id), ("year", "=", year)], limit=1)
        )
        return record.outside_turnover

    @staticmethod
    def _end_year(company):
        if company.athera_pph_final_type == "cooperative" and company.athera_pph_final_start_year:
            return company.athera_pph_final_start_year + COOPERATIVE_YEARS - 1
        if company.athera_pph_final_type == "legacy":
            return company.athera_pph_final_end_year or None
        return None

    def _warnings(self, company, year, total, outside, previous):
        warnings = []
        kind, start = company.athera_pph_final_type, company.athera_pph_final_start_year
        if not kind or not start:
            warnings.append(_("Jenis wajib pajak dan tahun mulai fasilitas belum diatur (Pengaturan → Perusahaan)."))
        else:
            end = self._end_year(company)
            if kind == "legacy" and not end:
                warnings.append(_("Tahun terakhir fasilitas badan lama belum diatur."))
            if year < start or (end and year > end):
                warnings.append(
                    _("Tahun %(year)s di luar masa fasilitas PPh Final (%(start)s–%(end)s): gunakan ketentuan umum.")
                    % {"year": year, "start": start, "end": end or "…"}
                )
        if previous > CAP:
            warnings.append(
                _("Omzet tahun %(year)s (termasuk di luar sistem) melebihi Rp4,8 miliar: periksa kelayakan tahun ini.")
                % {"year": year - 1}
            )
        if total + outside > CAP:
            warnings.append(
                _(
                    "Omzet tahun ini (termasuk di luar sistem) melebihi Rp4,8 miliar: "
                    "tahun pajak berikutnya tidak memenuhi syarat."
                )
            )
        return warnings

    @api.model
    def monthly(self, year, company_id=None):
        """Turnover, exemption, tax base and tax for January to December of ``year``."""
        company = self.env["athera.gl.tb.report"]._check_reader(company_id)
        year = self._year(year)
        currency = company.currency_id
        turnover = self._turnover_by_month(company, year)
        remaining = EXEMPTION if company.athera_pph_final_type == "individual" else 0.0
        months, cumulative = [], 0.0
        for month in range(1, 13):
            amount = currency.round(turnover.get(month, 0.0))
            cumulative += amount
            exempt = min(max(amount, 0.0), remaining)
            remaining -= exempt
            base = max(amount - exempt, 0.0)
            months.append(
                {
                    "month": month,
                    "label": MONTHS[month - 1],
                    "turnover": amount,
                    "cumulative": currency.round(cumulative),
                    "exempt": exempt,
                    "tax_base": base,
                    "tax": currency.round(base * RATE),
                }
            )
        outside = self._outside_turnover(company, year)
        previous = sum(self._turnover_by_month(company, year - 1).values()) + self._outside_turnover(company, year - 1)
        totals = {key: currency.round(sum(m[key] for m in months)) for key in ("turnover", "exempt", "tax_base", "tax")}
        return {
            "title": f"PPh Final UMKM {year}",
            "year": year,
            "company": company.name,
            "currency": currency.name,
            "taxpayer_type": dict(TAXPAYER_TYPES).get(company.athera_pph_final_type, ""),
            "rate": RATE,
            "months": months,
            "totals": totals,
            "outside_turnover": outside,
            "previous_year_turnover": currency.round(previous),
            "warnings": self._warnings(company, year, totals["turnover"], outside, previous),
        }

    @api.model
    def create_draft_entry(self, year, month, company_id=None):
        """Draft entry Dr expense / Cr payable for one month's tax; returns its id."""
        values = self.monthly(year, company_id)
        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        month = int(month)
        if not 1 <= month <= 12:
            raise UserError(_("Give a month from 1 to 12."))
        journal = company.athera_pph_final_journal_id
        expense = company.athera_pph_final_expense_account_id
        payable = company.athera_pph_final_payable_account_id
        if not (journal and expense and payable):
            raise UserError(_("Set the PPh Final journal, expense account and payable account on the company first."))
        tax = values["months"][month - 1]["tax"]
        if company.currency_id.is_zero(tax):
            raise UserError(
                _("No PPh Final is due for %(month)s %(year)s.") % {"month": MONTHS[month - 1], "year": values["year"]}
            )
        ref = f"PPh Final UMKM {values['year']}-{month:02d}"
        Move = self.env["account.move"].with_company(company)
        if Move.search_count([("company_id", "=", company.id), ("ref", "=", ref), ("state", "!=", "cancel")]):
            raise UserError(_("An entry %(ref)s already exists.") % {"ref": ref})
        label = f"{ref} (0,5% × {values['months'][month - 1]['tax_base']:,.0f})"
        move = Move.create(
            {
                "move_type": "entry",
                "date": date(values["year"], month, calendar.monthrange(values["year"], month)[1]),
                "journal_id": journal.id,
                "ref": ref,
                "line_ids": [
                    fields.Command.create({"account_id": expense.id, "name": label, "debit": tax, "credit": 0.0}),
                    fields.Command.create({"account_id": payable.id, "name": label, "debit": 0.0, "credit": tax}),
                ],
            }
        )
        return move.id

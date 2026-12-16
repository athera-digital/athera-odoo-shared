from datetime import date

from odoo import _, api, fields, models

from odoo.addons.athera_l10n_id_pph_final.models.pph_final import MONTHS

DKI_THRESHOLD = 42_000_000  # Perda DKI 1/2024 Pasal 45 ayat (2) huruf a, per month (note only)


class AtheraFnbReport(models.AbstractModel):
    """PBJT recap and food cost from posted journal items and kit BoMs.

    Public methods are the API over JSON-2 (``POST /json/2/athera.fnb.report/pbjt_monthly``).
    Rules and sources: ``docs/modules/athera_fnb/``.
    """

    _name = "athera.fnb.report"
    _description = "Athera FnB reports"

    def _monthly(self, company, year, domain):
        groups = (
            self.env["account.move.line"]
            .with_company(company)
            ._read_group(
                [
                    ("company_id", "=", company.id),
                    ("parent_state", "=", "posted"),
                    ("date", ">=", date(year, 1, 1)),
                    ("date", "<=", date(year, 12, 31)),
                    *domain,
                ],
                ["date:month"],
                ["balance:sum"],
            )
        )
        return {month.month: -balance for month, balance in groups}

    @api.model
    def pbjt_monthly(self, year, company_id=None):
        """Tax base and PBJT per month of ``year`` (credit side positive)."""
        company = self.env["athera.gl.tb.report"]._check_reader(company_id)
        year = self.env["athera.pph.final"]._year(year)
        currency = company.currency_id
        taxes = (
            self.env["account.tax"]
            .with_context(active_test=False)
            .search([("company_id", "=", company.id), ("athera_is_pbjt", "=", True)])
        )
        base = self._monthly(company, year, [("tax_ids", "in", taxes.ids)]) if taxes else {}
        tax = self._monthly(company, year, [("tax_line_id", "in", taxes.ids)]) if taxes else {}
        months = [
            {
                "month": month,
                "label": MONTHS[month - 1],
                "base": currency.round(base.get(month, 0.0)),
                "tax": currency.round(tax.get(month, 0.0)),
            }
            for month in range(1, 13)
        ]
        return {
            "title": f"Rekap PBJT {year}",
            "year": year,
            "company": company.name,
            "currency": currency.name,
            "taxes": taxes.mapped("name"),
            "months": months,
            "totals": {key: currency.round(sum(m[key] for m in months)) for key in ("base", "tax")},
            "note": _(
                "DKI Jakarta: penjualan sampai Rp42 juta per bulan bukan objek PBJT (Perda DKI 1/2024). "
                "Daerah lain mengikuti Perda masing-masing."
            ),
        }

    def _bom_cost(self, bom, company):
        cost = 0.0
        for line in bom.bom_line_ids:
            product = line.product_id.with_company(company)
            qty = line.uom_id._compute_quantity(line.product_qty, product.uom_id)
            cost += qty * product.standard_price
        return cost / (bom.uom_id._compute_quantity(bom.product_qty, bom.product_tmpl_id.uom_id) or 1.0)

    @api.model
    def food_cost(self, date_from, date_to, company_id=None):
        """Food cost % per menu item (kit BoM cost vs list price) and COGS / sales for the period."""
        company = self.env["athera.gl.tb.report"]._check_reader(company_id)
        date_from, date_to = self.env["athera.gl.tb.report"]._period(date_from, date_to)
        currency = company.currency_id
        boms = self.env["mrp.bom"].search(
            [
                ("type", "=", "phantom"),
                ("company_id", "in", [company.id, False]),
                ("product_tmpl_id.sale_ok", "=", True),
            ]
        )
        items = []
        for bom in boms.sorted(lambda b: b.product_tmpl_id.name):
            price = bom.product_tmpl_id.list_price
            cost = currency.round(self._bom_cost(bom, company))
            items.append(
                {
                    "product": bom.product_id.display_name or bom.product_tmpl_id.display_name,
                    "price": price,
                    "cost": cost,
                    "food_cost_pct": round(cost / price * 100, 2) if price else 0.0,
                }
            )
        sums = dict(
            self.env["account.move.line"]
            .with_company(company)
            ._read_group(
                [
                    ("company_id", "=", company.id),
                    ("parent_state", "=", "posted"),
                    ("date", ">=", date_from),
                    ("date", "<=", date_to),
                    ("account_id.account_type", "in", ("income", "expense_direct_cost")),
                ],
                ["account_id.account_type"],
                ["balance:sum"],
            )
        )
        sales = currency.round(-sums.get("income", 0.0))
        cogs = currency.round(sums.get("expense_direct_cost", 0.0))
        return {
            "title": f"Food Cost {fields.Date.to_string(date_from)} – {fields.Date.to_string(date_to)}",
            "company": company.name,
            "currency": currency.name,
            "items": items,
            "period": {
                "sales": sales,
                "cogs": cogs,
                "food_cost_pct": round(cogs / sales * 100, 2) if sales else 0.0,
            },
        }

import re
from collections import defaultdict
from datetime import date, datetime, time

import pytz
from lxml import etree

from odoo import _, api, models
from odoo.exceptions import UserError
from odoo.tools import float_round

from odoo.addons.athera_l10n_id_pph_final.models.pph_final import MONTHS

XSI = "http://www.w3.org/2001/XMLSchema-instance"
ANONYMOUS_NIK = "0000000000000000"
# Lampiran SPT Masa PPN per DJP converter "Retail (Digunggung 1.A5, 1.A9, 1B)"
TRX_LABELS = {"Normal": "I.A.5", "07": "I.A.9", "08": "I.A.9", "NoVAT": "I.B"}
XML_FIELDS = [
    ("TrxCode", "trx_code"),
    ("BuyerName", "buyer_name"),
    ("BuyerIdOpt", "buyer_id_opt"),
    ("BuyerIdNumber", "buyer_id_number"),
    ("GoodServiceOpt", "good_service"),
    ("SerialNo", "serial"),
    ("TransactionDate", "date"),
    ("TaxBaseSellingPrice", "base"),
    ("OtherTaxBaseSellingPrice", "other_base"),
    ("VAT", "vat"),
    ("STLG", "stlg"),
]


def _rupiah(amount):
    return int(float_round(amount, precision_digits=0))


class AtheraRetailReport(models.AbstractModel):
    """PPN recap of POS receipts not invoiced (faktur pajak digunggung) and its Coretax XML.

    Public methods are the API over JSON-2 (``POST /json/2/athera.retail.report/ppn_digunggung``).
    Rules and sources: ``docs/modules/athera_retail/``.
    """

    _name = "athera.retail.report"
    _description = "Athera retail reports"

    def _tax_groups(self, company):
        ref = self.env["account.chart.template"].with_company(company).ref
        groups = {
            key: ref(xmlid, raise_if_not_found=False)
            for key, xmlid in (
                ("default", "default_tax_group"),
                ("non_luxury", "l10n_id_tax_group_non_luxury_goods"),
                ("luxury", "l10n_id_tax_group_luxury_goods"),
                ("stlg", "l10n_id_tax_group_stlg"),
                ("zero", "l10n_id_tax_group_0"),
                ("exempt", "l10n_id_tax_group_exempt"),
                ("collector", "l10n_id_tax_group_vat_collector"),
            )
        }
        return {key: group for key, group in groups.items() if group}

    def _classify(self, taxes, groups):
        """(trx_code, non_luxury, stlg_rate) of a POS line, or None for VAT-collector lines."""
        by_group = {key: taxes.filtered(lambda t, g=group: t.tax_group_id == g) for key, group in groups.items()}
        if by_group.get("collector"):
            return None
        stlg_rate = sum(by_group["stlg"].mapped("amount")) if by_group.get("stlg") else 0.0
        if by_group.get("zero"):
            return "07", False, stlg_rate
        if by_group.get("exempt"):
            return "08", False, stlg_rate
        if any(by_group.get(key) for key in ("non_luxury", "luxury", "default", "stlg")):
            return "Normal", bool(by_group.get("non_luxury")), stlg_rate
        return "NoVAT", False, stlg_rate

    def _month_range_utc(self, year, month):
        tz = pytz.timezone(self.env.user.tz or "Asia/Jakarta")
        start = date(year, month, 1)
        end = date(year + month // 12, month % 12 + 1, 1)

        def to_utc(day):
            return tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)

        return tz, to_utc(start), to_utc(end)

    @api.model
    def ppn_digunggung(self, year, month, company_id=None, config_ids=None):
        """Rows of the monthly retail PPN recap (see SPEC)."""
        company = self.env["athera.gl.tb.report"]._check_reader(company_id)
        year = self.env["athera.pph.final"]._year(year)
        try:
            month = int(month)
        except (TypeError, ValueError):
            month = 0
        if not 1 <= month <= 12:
            raise UserError(_("Give a month between 1 and 12."))
        if company.currency_id.name != "IDR":
            raise UserError(_("The retail PPN recap needs a company in IDR."))
        tz, start, end = self._month_range_utc(year, month)
        domain = [
            ("company_id", "=", company.id),
            ("state", "in", ("paid", "done")),
            ("date_order", ">=", start),
            ("date_order", "<", end),
        ]
        if config_ids:
            domain.append(("config_id", "in", list(config_ids)))
        orders = self.env["pos.order"].sudo().search(domain, order="date_order, id")
        invoiced = orders.filtered("is_singly_invoiced")
        groups = self._tax_groups(company)
        sums = defaultdict(lambda: {"base": 0.0, "booked": 0.0})
        collector_orders = set()
        for order in orders - invoiced:
            day = pytz.utc.localize(order.date_order).astimezone(tz).date()
            goods_taxes = {
                frozenset(line.tax_ids_after_fiscal_position.ids)
                for line in order.lines
                if line.product_id.type != "service" and line.price_unit >= 0
            }
            for line in order.lines:
                taxes = line.tax_ids_after_fiscal_position
                kind = self._classify(taxes, groups)
                if kind is None:
                    collector_orders.add(order.name)
                    continue
                trx_code, non_luxury, stlg_rate = kind
                if line.price_unit < 0:
                    # discount / promotion line (a service product in CE): follows the goods it discounts
                    good_service = "A" if frozenset(taxes.ids) in goods_taxes else "B"
                else:
                    good_service = "B" if line.product_id.type == "service" else "A"
                key = (day, order.config_id, trx_code, good_service, non_luxury, stlg_rate)
                # signed by qty (refunds negative), whatever the stored subtotals say
                amounts = taxes.compute_all(
                    line.price_unit * (1 - (line.discount or 0.0) / 100.0),
                    order.currency_id,
                    line.qty,
                    product=line.product_id,
                    partner=order.partner_id,
                )
                sums[key]["base"] += amounts["total_excluded"]
                sums[key]["booked"] += amounts["total_included"] - amounts["total_excluded"]
        rows, warnings = [], []
        serials = defaultdict(int)
        for key in sorted(sums, key=lambda k: (k[0], k[1].id, k[2], k[3], k[4], k[5])):
            day, config, trx_code, good_service, non_luxury, stlg_rate = key
            base = _rupiah(sums[key]["base"])
            other_base = _rupiah(base * 11 / 12) if non_luxury else base
            vat = 0 if trx_code == "NoVAT" else _rupiah(other_base * 12 / 100)
            serials[(config.id, day)] += 1
            row = {
                "trx_code": trx_code,
                "lampiran": TRX_LABELS[trx_code],
                "buyer_name": f"PENJUALAN {config.name} {day:%d-%m-%Y}",
                "buyer_id_opt": "NIK",
                "buyer_id_number": ANONYMOUS_NIK,
                "good_service": good_service,
                "serial": f"{config.id}-{day:%Y%m%d}-{serials[(config.id, day)]}",
                "date": day.isoformat(),
                "shop": config.name,
                "base": base,
                "other_base": other_base,
                "vat": vat,
                "stlg": _rupiah(other_base * stlg_rate / 100),
                "booked_tax": company.currency_id.round(sums[key]["booked"]),
            }
            if base < 0:
                warnings.append(
                    _(
                        "%(date)s %(shop)s: returns exceed sales (%(base)s); correct this row in Coretax.",
                        date=row["date"],
                        shop=config.name,
                        base=base,
                    )
                )
            rows.append(row)
        if collector_orders:
            warnings.append(
                _(
                    "Left out, taxed for a VAT collector (needs a normal tax invoice): %s",
                    ", ".join(sorted(collector_orders)),
                )
            )
        totals = {key: sum(row[key] for row in rows) for key in ("base", "other_base", "vat", "stlg")}
        totals["booked_tax"] = company.currency_id.round(sum(row["booked_tax"] for row in rows))
        return {
            "title": f"PPN Digunggung (POS) {MONTHS[month - 1]} {year}",
            "year": year,
            "month": month,
            "company": company.name,
            "npwp": company.vat or "",
            "currency": company.currency_id.name,
            "shops": sorted({row["shop"] for row in rows}),
            "rows": rows,
            "totals": totals,
            "invoiced_left_out": len(invoiced),
            "warnings": warnings,
        }

    @api.model
    def ppn_digunggung_xml(self, year, month, company_id=None, config_ids=None):
        """Coretax XML (DJP template "Retail (Digunggung 1.A5, 1.A9, 1B)") as a string."""
        values = self.ppn_digunggung(year, month, company_id, config_ids)
        tin = re.sub(r"\D", "", values["npwp"])
        if len(tin) != 16:
            raise UserError(_("Set the company NPWP (16 digits) before making the Coretax XML."))
        if not values["rows"]:
            raise UserError(_("No POS sales to report in %s.", values["title"]))
        if any(row["base"] < 0 for row in values["rows"]):
            raise UserError("\n".join(values["warnings"]))
        root = etree.Element(
            "RetailInvoiceBulk",
            {f"{{{XSI}}}noNamespaceSchemaLocation": "schema.xsd"},
            nsmap={"xsi": XSI},
        )
        etree.SubElement(root, "TIN").text = tin
        etree.SubElement(root, "TaxPeriodMonth").text = str(values["month"])
        etree.SubElement(root, "TaxPeriodYear").text = str(values["year"])
        invoices = etree.SubElement(root, "ListOfRetailInvoice")
        for row in values["rows"]:
            invoice = etree.SubElement(invoices, "RetailInvoice")
            for tag, key in XML_FIELDS:
                etree.SubElement(invoice, tag).text = str(row[key])
            etree.SubElement(invoice, "Info")
        return etree.tostring(root, xml_declaration=True, encoding="utf-8", pretty_print=True).decode()

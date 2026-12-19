from odoo import api, models

from ..models.barcode import COMMAND_PREFIX


class ReportCommandSheet(models.AbstractModel):
    _name = "report.athera_stock_barcode.report_command_sheet"
    _description = "Barcode Command Sheet"

    @api.model
    def _get_report_values(self, docids, data=None):
        _ = self.env._
        labels = {
            "VALIDATE": _("Validate"),
            "CANCEL": _("Cancel"),
            "MAIN": _("Main menu"),
            "PACK": _("Put in pack"),
            "SCRAP": _("Scrap"),
            "PRINT": _("Print"),
            "FILL": _("Fill the line"),
        }
        return {
            "docs": self.env["res.company"].browse(docids),
            "commands": [(COMMAND_PREFIX + code, label) for code, label in labels.items()],
        }

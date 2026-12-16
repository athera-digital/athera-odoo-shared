from odoo import _, models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _validate_tax_groups(self):
        """PPN besaran tertentu invoices: code 05 and no other tax (one Coretax code per invoice)."""
        bt_moves = self.filtered(lambda m: m.invoice_line_ids.tax_ids.filtered("athera_is_ppn_bt"))
        errors = super(AccountMove, self - bt_moves)._validate_tax_groups()
        for move in bt_moves:
            name = move.name or ""
            taxes = move.invoice_line_ids.filtered(lambda line: line.display_type == "product").tax_ids
            if move.l10n_id_kode_transaksi != "05":
                errors.append(_("Invoice %s: PPN besaran tertentu harus memakai kode transaksi 05.", name))
            if taxes - taxes.filtered("athera_is_ppn_bt"):
                errors.append(_("Invoice %s: PPN besaran tertentu tidak boleh digabung dengan pajak lain.", name))
        return errors

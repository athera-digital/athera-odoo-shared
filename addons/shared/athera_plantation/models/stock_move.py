from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = "stock.move"

    athera_block_id = fields.Many2one("athera.plantation.block", string="Block", index="btree_not_null", copy=False)
    athera_analytic = fields.Boolean(copy=False, help="Material issued to the block: cost on its analytic account.")

    def _get_analytic_distribution(self):
        if self.athera_analytic and self.athera_block_id.analytic_account_id:
            return {str(self.athera_block_id.analytic_account_id.id): 100}
        return super()._get_analytic_distribution()


class StockPicking(models.Model):
    _inherit = "stock.picking"

    @api.model
    def _athera_plantation_location(self, company, kind):
        """Virtual location per company: 'harvest' (crop comes from the field) or 'field' (material used there)."""
        xmlid = {"harvest": "Plantation Harvest", "field": "Plantation Field Use"}[kind]
        Location = self.env["stock.location"].sudo()
        location = Location.search([("company_id", "=", company.id), ("athera_plantation_kind", "=", kind)], limit=1)
        if not location:
            values = {
                "name": self.env._(xmlid),
                "usage": "production" if kind == "harvest" else "inventory",
                "company_id": company.id,
                "athera_plantation_kind": kind,
            }
            if kind == "field" and company.athera_plt_material_account_id:
                values["valuation_account_id"] = company.athera_plt_material_account_id.id
            location = Location.create(values)
        return location

    @api.model
    def _athera_plantation_warehouse(self, company):
        warehouse = self.env["stock.warehouse"].sudo().search([("company_id", "=", company.id)], limit=1)
        if not warehouse:
            raise UserError(self.env._("Company %s has no warehouse.", company.name))
        return warehouse

    @api.model
    def _athera_plantation_transfer(self, company, per_block, incoming, origin, date, materials=None):
        """Validated transfer of crop per block (harvest, or its reversal) or of materials to a block.

        per_block: {block: kg} for crop; materials: [(block, product, qty)] for field use.
        """
        warehouse = self._athera_plantation_warehouse(company)
        stock = warehouse.lot_stock_id
        if materials is not None:
            field = self._athera_plantation_location(company, "field")
            source, dest, picking_type = stock, field, warehouse.out_type_id or warehouse.int_type_id
            lines = [(block, product, qty, True) for block, product, qty in materials]
        else:
            harvest = self._athera_plantation_location(company, "harvest")
            if incoming:
                source, dest, picking_type = harvest, stock, warehouse.in_type_id
            else:
                source, dest, picking_type = stock, harvest, warehouse.out_type_id
            lines = [(block, block.crop_id.product_id, kg, False) for block, kg in per_block.items()]
        lines = [line for line in lines if line[2] > 0]
        if not lines:
            return self.browse()
        picking = (
            self.sudo()
            .with_company(company)
            .create(
                {
                    "picking_type_id": picking_type.id,
                    "location_id": source.id,
                    "location_dest_id": dest.id,
                    "origin": origin,
                    "company_id": company.id,
                    "move_ids": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "product_uom_qty": qty,
                                "uom_id": product.uom_id.id,
                                "location_id": source.id,
                                "location_dest_id": dest.id,
                                "company_id": company.id,
                                "athera_block_id": block.id,
                                "athera_analytic": analytic,
                            }
                        )
                        for block, product, qty, analytic in lines
                    ],
                }
            )
        )
        picking.move_ids._action_confirm(merge=False)  # one move per block
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.with_context(skip_backorder=True, skip_sms=True).button_validate()
        if picking.state != "done":
            raise UserError(self.env._("The stock transfer %s could not be validated.", picking.name))
        if date:
            picking.move_ids.write({"date": fields.Datetime.to_datetime(date)})
            picking.move_ids.analytic_account_line_ids.write({"date": date})
        return picking


class StockLocation(models.Model):
    _inherit = "stock.location"

    athera_plantation_kind = fields.Selection(
        [("harvest", "Plantation Harvest"), ("field", "Plantation Field Use")], copy=False, index="btree_not_null"
    )

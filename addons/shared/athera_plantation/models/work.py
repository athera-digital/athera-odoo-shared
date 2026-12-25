from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .piece_rate import WORK_TYPES

STATES = [("draft", "Draft"), ("done", "Done"), ("cancel", "Cancelled")]
DOSAGE = [("total", "Total"), ("tree", "Per Tree"), ("ha", "Per ha")]


class AtheraPlantationWork(models.Model):
    """Field work order (perawatan) on one block."""

    _name = "athera.plantation.work"
    _description = "Field Work Order"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    block_id = fields.Many2one("athera.plantation.block", required=True, check_company=True, index=True, tracking=True)
    afdeling_id = fields.Many2one(related="block_id.afdeling_id", store=True)
    work_type = fields.Selection([w for w in WORK_TYPES if w[0] != "harvest"], required=True, default="fertilise")
    mandor_id = fields.Many2one("hr.employee", check_company=True)
    mandor_user_id = fields.Many2one(related="mandor_id.user_id", store=True, string="Mandor User")
    state = fields.Selection(STATES, default="draft", required=True, readonly=True, tracking=True, copy=False)
    worker_ids = fields.One2many("athera.plantation.work.worker", "work_id", string="Workers", copy=True)
    material_ids = fields.One2many("athera.plantation.work.material", "work_id", string="Materials", copy=True)
    picking_id = fields.Many2one("stock.picking", string="Material Issue", readonly=True, copy=False)
    wage_ids = fields.One2many("athera.plantation.wage", "work_id", string="Piece-rate Pay", readonly=True)
    total_hk = fields.Float(string="Total HK", compute="_compute_totals", store=True, digits=(16, 2))
    labour_cost = fields.Monetary(
        string="Labour Cost (estimate)", compute="_compute_totals", store=True, groups="athera_plantation.group_manager"
    )
    note = fields.Text()

    @api.depends("block_id", "work_type", "date")
    def _compute_name(self):
        types = dict(self._fields["work_type"]._description_selection(self.env))
        for rec in self:
            rec.name = f"{types.get(rec.work_type, '')} · {rec.block_id.code or ''} · {rec.date or ''}"

    @api.depends("worker_ids.hk", "company_id.athera_plt_daily_rate")
    def _compute_totals(self):
        for rec in self:
            rec.total_hk = sum(rec.worker_ids.mapped("hk"))
            rec.labour_cost = rec.total_hk * rec.company_id.athera_plt_daily_rate

    # Security audit 2026-12-26: `state` moves only through the actions, which write it with sudo.
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (
            any(vals.get("state", "draft") != "draft" for vals in vals_list)
            or self.env.context.get("default_state", "draft") != "draft"
        ):
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals and not self.env.su:
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().write(vals)

    def action_done(self):
        for rec in self.filtered(lambda r: r.state == "draft"):
            if not rec.worker_ids and not rec.material_ids:
                raise UserError(self.env._("Add the workers or the materials first."))
            materials = [(rec.block_id, m.product_id, m.quantity) for m in rec.material_ids if m.quantity > 0]
            if materials:
                rec.picking_id = self.env["stock.picking"]._athera_plantation_transfer(
                    rec.company_id, {}, False, rec.name, rec.date, materials=materials
                )
            rec._make_wages()
            rec.sudo().state = "done"
        return True

    def _make_wages(self):
        self.ensure_one()
        rate = self.env["athera.plantation.rate"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("crop_id", "=", self.block_id.crop_id.id),
                ("work_type", "=", self.work_type),
            ],
            limit=1,
        )
        if not rate:
            return
        qty = defaultdict(float)
        for worker in self.worker_ids:
            qty[worker.employee_id] += worker.quantity
        vals = []
        for employee, value in qty.items():
            wage, premium, penalty = rate._pay(value)
            vals.append(
                {
                    "company_id": self.company_id.id,
                    "date": self.date,
                    "employee_id": employee.id,
                    "work_id": self.id,
                    "rate_id": rate.id,
                    "quantity": value,
                    "basis": rate.basis,
                    "wage": wage,
                    "premium": premium,
                    "penalty": penalty,
                }
            )
        self.env["athera.plantation.wage"].sudo().create(vals)

    def action_cancel(self):
        for rec in self:
            if rec.state == "done":
                raise UserError(self.env._("A finished work order cannot be cancelled; return the material by hand."))
        self.sudo().state = "cancel"
        return True

    def action_draft(self):
        self.filtered(lambda r: r.state == "cancel").sudo().state = "draft"
        return True

    def unlink(self):
        if any(rec.state == "done" for rec in self):
            raise UserError(self.env._("A finished work order cannot be deleted."))
        return super().unlink()


class AtheraPlantationWorkWorker(models.Model):
    _name = "athera.plantation.work.worker"
    _description = "Field Work Worker"
    _check_company_auto = True

    work_id = fields.Many2one("athera.plantation.work", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="work_id.company_id", store=True)
    employee_id = fields.Many2one("hr.employee", string="Worker", required=True, check_company=True)
    hk = fields.Float(string="HK", default=1.0, digits=(16, 2), help="Working days (hari kerja).")
    quantity = fields.Float(digits=(16, 2), help="Output for piece-rate work (e.g. trees, ha).")

    @api.constrains("hk", "quantity")
    def _check_positive(self):
        for rec in self:
            if rec.hk < 0 or rec.quantity < 0:
                raise ValidationError(self.env._("Working days and output cannot be negative."))


class AtheraPlantationWorkMaterial(models.Model):
    _name = "athera.plantation.work.material"
    _description = "Field Work Material"
    _check_company_auto = True

    work_id = fields.Many2one("athera.plantation.work", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="work_id.company_id", store=True)
    product_id = fields.Many2one("product.product", required=True, domain=[("is_storable", "=", True)])
    uom_id = fields.Many2one(related="product_id.uom_id")
    dosage_type = fields.Selection(DOSAGE, string="Dosage", required=True, default="total")
    dosage = fields.Float(digits=(16, 3))
    quantity = fields.Float(compute="_compute_quantity", store=True, readonly=False, digits=(16, 2))

    @api.depends("dosage_type", "dosage", "work_id.block_id")
    def _compute_quantity(self):
        for rec in self:
            block = rec.work_id.block_id
            if rec.dosage_type == "tree":
                rec.quantity = rec.dosage * block.tree_count
            elif rec.dosage_type == "ha":
                rec.quantity = rec.dosage * block.area
            elif not rec.quantity:
                rec.quantity = rec.dosage

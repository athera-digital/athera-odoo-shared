from random import randint

from odoo import fields, models


class AtheraHelpdeskTag(models.Model):
    _name = "athera.helpdesk.tag"
    _description = "Helpdesk Tag"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    color = fields.Integer(default=lambda self: randint(1, 11))
    active = fields.Boolean(default=True)

    _name_unique = models.Constraint("UNIQUE(name)", "A tag with this name already exists.")

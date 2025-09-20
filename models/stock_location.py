# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class StockLocation(models.Model):
    _inherit = 'stock.location'

    is_consignment_location = fields.Boolean(
        string='Is Consignment Location',
        default=False,
        help="Check this box if this location is used for a specific partner's consigned stock (internal type)."
    )
    consignment_partner_id = fields.Many2one(
        'res.partner',
        string='Consignment Partner',
        help="The partner to whom this internal consignment location is dedicated.",
        index=True,
        copy=False
    )

    @api.constrains('is_consignment_location', 'consignment_partner_id')
    def _check_consignment_location(self):
        for location in self:
            if location.is_consignment_location and not location.consignment_partner_id:
                raise ValidationError(_("Consignment location must have a consignment partner."))

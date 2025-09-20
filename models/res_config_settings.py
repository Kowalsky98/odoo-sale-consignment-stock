# -*- coding: utf-8 -*-

from odoo import api, fields, models, _

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    consignment_warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Default Consignment Warehouse (Stock)',
        related='company_id.consignment_warehouse_id',
        domain="[('company_id', '=', company_id)]",
        readonly=False,
        help="This warehouse will be used as the default for new consignment partner locations. It's managed by the Consignment Stock module.")

    consigned_auto_confirm_client_picking = fields.Boolean(
        string='Auto Confirm Client Picking',
        config_parameter='sale_consignment_gn_stock.consigned_auto_confirm_client_picking',
        default=False,
        help="If enabled, the client picking will be automatically confirmed when the consignment is confirmed.")
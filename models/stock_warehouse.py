# -*- coding: utf-8 -*-

from odoo import models, fields

class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    is_consigned_warehouse = fields.Boolean(
        string='Is Consignment Warehouse',
        default=False,
        help="Check this box if this warehouse is dedicated to managing consigned stock."
    ) 
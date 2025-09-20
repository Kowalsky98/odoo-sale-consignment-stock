from odoo import models, fields, api, _


class ResCompany(models.Model):
    _inherit = 'res.company'
    
    consignment_warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Consignment Warehouse',
        help='Warehouse used for consignment orders',
        check_company=True,
    )
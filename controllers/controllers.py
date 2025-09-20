# -*- coding: utf-8 -*-
# from odoo import http


# class SaleConsignmentGnStock(http.Controller):
#     @http.route('/sale_consignment_gn_stock/sale_consignment_gn_stock', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/sale_consignment_gn_stock/sale_consignment_gn_stock/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('sale_consignment_gn_stock.listing', {
#             'root': '/sale_consignment_gn_stock/sale_consignment_gn_stock',
#             'objects': http.request.env['sale_consignment_gn_stock.sale_consignment_gn_stock'].search([]),
#         })

#     @http.route('/sale_consignment_gn_stock/sale_consignment_gn_stock/objects/<model("sale_consignment_gn_stock.sale_consignment_gn_stock"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('sale_consignment_gn_stock.object', {
#             'object': obj
#         })


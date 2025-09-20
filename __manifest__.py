# -*- coding: utf-8 -*-
{
    'name': "Sale Consignment GN Stock",

    'summary': "Sale Consignment GN Stock",

    'description': """
    Sale Consignment GN Stock
    """,

    'author': "Ricardo Pérez",
    'website': "https://www.github.com/ric98esley",

    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/15.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    'category': 'Sales',
    'version': '0.1',

    # any module necessary for this one to work correctly
    'depends': ['base', 'sale_consignment_gn', 'stock'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'data/consignment_stock_data.xml',
        'views/consigned_stock_locations_views.xml',
        'views/consigned_stock_picking_views.xml',
        'views/consigned_stock_warehouse_views.xml',
        'views/res_config_settings_views.xml',
        'views/consigned_order_line_views.xml',
        'views/consigned_res_partner_views.xml',
        'views/consigned_order_views.xml',
        'views/menu_views.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
    'installable': True,
    'auto_install': True,
    'license': 'LGPL-3',
}


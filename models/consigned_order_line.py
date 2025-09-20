from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError

class ConsignedOrderLine(models.Model):
    _inherit = 'consigned.order.line'

    """ Movements """
    stock_move_ids = fields.One2many('stock.move', 'consignment_line_id', string='Stock Movements')
    picking_ids = fields.Many2many(
        'stock.picking',
        string='Transfers',
        compute='_compute_picking_ids',
        store=True
    )
    qty_delivered = fields.Float(
        string='Delivered Quantity',
        compute='_compute_qty_delivered',
        store=True,
        digits='Product Unit of Measure',
    )
    qty_delivered_method = fields.Selection([
        ('manual', 'Manual'),
        ('stock_move', 'Stock Moves'),
    ], string="Method to update delivered qty", compute='_compute_qty_delivered_method', store=True)

    stock_move_count = fields.Integer(string='Movement Count', compute='_compute_movement_count')
    tracking_count = fields.Integer(string='Tracking Count', compute='_compute_tracking_count')

    """ Computed fields """
    @api.depends('product_id')
    def _compute_qty_delivered_method(self):
        """
        Determine the method to compute delivered quantity.
        For consignment products, we use stock moves.
        """
        for line in self:
            if line.product_id and line.product_id.type == 'consu':
                line.qty_delivered_method = 'stock_move'
            else:
                line.qty_delivered_method = 'manual'

    @api.depends('stock_move_ids.state', 'stock_move_ids.quantity', 'stock_move_ids.product_uom')
    def _compute_qty_delivered(self):
        """
        Compute delivered quantity based on stock moves.
        Similar to sale_stock implementation but for consignment orders.
        """
        for line in self:
            if line.qty_delivered_method == 'stock_move':
                qty = 0.0
                outgoing_moves, incoming_moves = line._get_outgoing_incoming_moves()
                
                # Add quantities from outgoing moves (deliveries)
                for move in outgoing_moves:
                    if move.state != 'done':
                        continue
                    qty += move.product_uom._compute_quantity(
                        move.quantity, 
                        line.product_id.uom_id, 
                        rounding_method='HALF-UP'
                    )
                
                # Subtract quantities from incoming moves (returns)
                for move in incoming_moves:
                    if move.state != 'done':
                        continue
                    qty -= move.product_uom._compute_quantity(
                        move.quantity, 
                        line.product_id.uom_id, 
                        rounding_method='HALF-UP'
                    )
                
                line.qty_delivered = qty
            else:
                # Keep existing value for manual method
                pass

    def _get_outgoing_incoming_moves(self):
        """
        Get outgoing and incoming moves for this consignment line.
        Outgoing moves are deliveries to consignment locations.
        Incoming moves are returns from consignment locations.
        """
        outgoing_moves = self.env['stock.move']
        incoming_moves = self.env['stock.move']
        
        # Get the consignment location for this partner
        consignment_location = self.partner_id.consignment_location_id
        
        for move in self.stock_move_ids:
            # Outgoing: from warehouse to consignment location
            if (move.location_dest_id == consignment_location or 
                move.location_dest_id.is_consignment_location):
                outgoing_moves |= move
            # Incoming: from consignment location back to warehouse
            elif (move.location_id == consignment_location or 
                  move.location_id.is_consignment_location):
                incoming_moves |= move
                
        return outgoing_moves, incoming_moves

    @api.depends('stock_move_ids')
    def _compute_movement_count(self):
        for line in self:
            line.stock_move_count = len(line.stock_move_ids)

    @api.depends('stock_move_ids.move_line_ids')
    def _compute_tracking_count(self):
        for line in self:
            line.tracking_count = len(line.stock_move_ids.mapped('move_line_ids'))

    @api.depends('stock_move_ids.picking_id')
    def _compute_picking_ids(self):
        for line in self:
            line.picking_ids = line.stock_move_ids.mapped('picking_id')

    """ Actions """
    def _action_add_partner_stock(self):
        for line in self:
            # check if the partner is already in the stock.location table
            partner_location = self.env['stock.location'].search([('name', '=', line.partner_id.name), ('location_id', '=', line.order_id.warehouse_id.partner_id.id)])
            if not partner_location:
                # create a new stock.location
                self.env['stock.location'].create({
                    'name': line.partner_id.name,
                    'location_id': line.order_id.warehouse_id.partner_id.id})

    def action_view_moves(self):
        self.ensure_one()
        return {
            'name': 'Stock Moves',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move',
            'view_mode': 'list',
            'domain': [('id', 'in', self.stock_move_ids.ids)],
        }

    def action_view_pickings(self):
        self.ensure_one()
        return {
            'name': 'Transfers',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list',
            'domain': [('id', 'in', self.picking_ids.ids)],
        }

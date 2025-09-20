from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

class ConsignedOrder(models.Model):
    _inherit = 'consigned.order'

    ## Movement
    movement_count = fields.Integer(
        string='Movement Count',
        compute='_compute_movement_count'
    )

    ## Tracking
    tracking_count = fields.Integer(
        string='Tracking Count',
        compute='_compute_tracking_count'
    )

    ## Picking
    picking_ids = fields.One2many('stock.picking', 'consignment_id', string='Transfers')
    picking_count = fields.Integer(string='Transfer Count', compute='_compute_picking_count')

    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Warehouse',
        required=True,
        default=lambda self: self._default_warehouse_id()
    )

    ## Actions

    def _on_actions_confirm(self):
        res = super(ConsignedOrder, self)._on_actions_confirm()
        # Create outgoing picking
        picking_out = self._create_picking()
        return res

    def _on_actions_done(self):
        res = super(ConsignedOrder, self)._on_actions_done()
        # Create return picking
        self._action_create_return()
        self._make_picking_outgoing_from_consignment()
        return res

    def action_view_movements(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Movimientos',
            'res_model': 'consigned.order.line',
            'view_mode': 'list,form',
            'domain': [('order_id', '=', self.id)],
        }

    def action_view_pickings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Transfers',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.picking_ids.ids)],
        }

    ## Computed

    @api.depends('picking_ids')
    def _compute_picking_count(self):
        for order in self:
            order.picking_count = len(order.picking_ids)

    @api.depends('order_line_ids')
    def _compute_movement_count(self):
        for order in self:
            order.movement_count = sum(line.stock_move_count for line in order.order_line_ids)

    @api.depends('order_line_ids')
    def _compute_tracking_count(self):
        for order in self:
            order.tracking_count = sum(line.tracking_count for line in order.order_line_ids)

    @api.depends('order_line_ids')
    def _make_picking_outgoing_from_consignment(self):
        """
        Create outgoing picking from consignment location to Partner/Customer location.
        This function transfers the sold goods (remaining_quantity) from consignment to customer.
        It can handle multiple orders in batch.
        """
        created_pickings = self.env['stock.picking']
        errors = []
        
        for order in self:
            try:
                # Verify there are order lines with remaining quantity (sold products)
                lines_to_transfer = order.order_line_ids.filtered(lambda l: l.remaining_quantity > 0)
                if not lines_to_transfer:
                    continue  # Skip orders with no sold products

                if not self._check_partner_consignment_location():
                    errors.append(_("Order %s: The partner '%s' does not have a consignment location configured.") % (order.name, order.partner_id.name))
                    continue
                
                # Get customer location (usually customers location or partner property)
                customer_location = order.partner_id.property_stock_customer
                if not customer_location:
                    # Fallback to default customer location
                    customer_location = self.env.ref('stock.stock_location_customers', raise_if_not_found=False)
                    if not customer_location:
                        errors.append(_("Order %s: No customer location found for partner '%s'.") % (order.name, order.partner_id.name))
                        continue

                picking_type_id = order.warehouse_id.out_type_id
                if not picking_type_id:
                    picking_type_id = self.env['stock.picking.type'].search([
                        ('code', '=', 'outgoing'),
                        ('warehouse_id', '=', order.warehouse_id.id)
                    ], limit=1)
                
                if not picking_type_id:
                    errors.append(_("Order %s: No outgoing picking type found for warehouse '%s'.") % (order.name, order.warehouse_id.name))
                    continue
                
                # Create outgoing picking: from consignment location to customer location
                outgoing_picking = self.env['stock.picking'].create({
                    'partner_id': order.partner_id.id,
                    'picking_type_id': picking_type_id.id,
                    'location_id': order.partner_id.consignment_location_id.id,  # Origin: consignment location
                    'location_dest_id': customer_location.id,  # Destination: customer location
                    'consignment_id': order.id,
                    'origin': _('Sale from %s') % order.name,
                    'move_type': 'direct',
                })
                
                # Create stock moves for each line with remaining quantity (sold quantity)
                moves = []
                for line in lines_to_transfer:
                    moves.append(self._prepare_stock_move(outgoing_picking, line.product_id, line.remaining_quantity))
                self._create_stock_move(moves)
                
                # Confirm the picking to make it ready for processing
                outgoing_picking.action_confirm()
                
                # Immediately process the picking (mark as done)
                # Since this represents final sales, we want to complete the transfer immediately
                try:
                    outgoing_picking.action_done()
                except Exception as e:
                    # If auto-processing fails, log it but keep the picking confirmed
                    logging.getLogger(__name__).warning(
                        "Could not auto-process picking %s for order %s: %s", 
                        outgoing_picking.name, order.name, str(e)
                    )
                    
                if self.env['ir.config_parameter'].sudo().get_param('sale_consignment_gn_stock.consigned_auto_confirm_client_picking') == 'True':
                    outgoing_picking.button_validate()

                created_pickings |= outgoing_picking

            except Exception as e:
                errors.append(_("Order %s: Unexpected error - %s") % (order.name, str(e)))
        
        # Log errors if any
        if errors:
            logging.getLogger(__name__).warning("Errors creating outgoing pickings:\n%s", '\n'.join(errors))
        
        # Return the created pickings for further processing if needed
        return created_pickings

    @api.depends('order_line_ids')
    def _action_create_return(self):
        created_pickings = self.env['stock.picking']
        errors = []
        
        for order in self:
            try:
                # Verify there are order lines with returned quantities
                lines_to_return = order.order_line_ids.filtered(lambda l: l.returned_quantity > 0)
                if not lines_to_return:
                    errors.append(_("Order %s: No products to return. Please set the returned quantities on the order lines.") % order.name)
                    continue

                # Verify that the partner has a consignment location
                if not self._check_partner_consignment_location():
                    errors.append(_("Order %s: The partner '%s' does not have a consignment location configured.") % (order.name, order.partner_id.name))
                    continue

                # Create return picking: from consignment location back to warehouse
                picking_type_id = order.warehouse_id.in_type_id  # Use incoming type for returns
                location_id = order.partner_id.consignment_location_id  # Origin: consignment location
                location_dest_id = order.warehouse_id.lot_stock_id  # Destination: warehouse stock
                
                return_picking = self.env['stock.picking'].create({
                    'partner_id': order.partner_id.id,
                    'picking_type_id': picking_type_id.id,
                    'location_id': location_id.id,
                    'location_dest_id': location_dest_id.id,
                    'consignment_id': order.id,
                    'origin': _('Return from %s') % order.name,
                    'move_type': 'direct',
                })

                # Create stock moves for each line with returned quantity
                moves = []
                for line in lines_to_return:
                    moves.append(self._prepare_stock_move(return_picking, line.product_id, line.returned_quantity))
                self._create_stock_move(moves)

                # Confirm the picking to make it ready for processing
                return_picking.action_confirm()
                created_pickings |= return_picking
                
            except Exception as e:
                errors.append(_("Order %s: Unexpected error - %s") % (order.name, str(e)))

        return created_pickings

    @api.depends('order_line_ids')
    def _create_picking(self):
        # Verificar que el partner tenga una ubicación de consignación
        if not self._check_partner_consignment_location():
            raise UserError(_("The partner '%s' does not have a consignment location configured. Please ensure the partner is properly set up as a consignment customer.") % self.partner_id.name)
        
        # Para entregas: del warehouse hacia la ubicación de consignación del cliente
        picking_type_id = self.warehouse_id.int_type_id
        location_id = self.warehouse_id.lot_stock_id  # Origen: stock principal del warehouse
        location_dest_id = self.partner_id.consignment_location_id  # Destino: ubicación de consignación del cliente

        picking = self.env['stock.picking'].create({
            'partner_id': self.partner_id.id,
            'picking_type_id': picking_type_id.id,
            'location_id': location_id.id,
            'location_dest_id': location_dest_id.id,
            'consignment_id': self.id,
            'origin': self.name,
        })

        moves = []
        for line in self.order_line_ids:
            moves.append(self._prepare_stock_move(picking, line.product_id, line.quantity))
        self._create_stock_move(moves)

        return picking


    ## Methods

    def _get_picking_location(self):
        return self.warehouse_id.lot_stock_id
        
    def _get_customer_location(self):
        return self.partner_id.consignment_location_id
    
    def _create_stock_move(self, moves):
        for move in moves:
            self.env['stock.move'].create(move)
    
    def _prepare_stock_move(self, picking, product_id, quantity):
        return {
            'name': product_id.name,
            'product_id': product_id.id,
            'product_uom_qty': quantity,
            'product_uom': product_id.uom_id.id,
            'picking_id': picking.id,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
        }

    def _check_partner_consignment_location(self):
        if not self.partner_id.consignment_location_id:
            return False
        return True

    ## Default
    def _default_warehouse_id(self):
        company_id = self.env.company
        warehouse_id = company_id.consignment_warehouse_id
        if warehouse_id:
            return warehouse_id
        return self.env['stock.warehouse'].search([('company_id', '=', company_id.id)], limit=1)
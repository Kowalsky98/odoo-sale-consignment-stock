# -*- coding: utf-8 -*-

from odoo import models, fields, api

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    consignment_id = fields.Many2one('consigned.order', compute="_compute_consignment_id", inverse="_set_consignment_id", string="Consignment Order", store=True, index='btree_not_null')
    is_consignment = fields.Boolean(string='Is Consignment', compute='_compute_is_consignment', store=True)
    settlement_date = fields.Date(string='Settlement Date', related='consignment_id.settlement_date', store=True)
    
    @api.onchange('consignment_id.settlement_date')
    def _onchange_consignment_id(self):
        if self.consignment_id:
            self.settlement_date = self.consignment_id.settlement_date

    @api.depends('group_id')
    def _compute_consignment_id(self):
        for picking in self:
            picking.consignment_id = picking.group_id.consignment_id

    def _set_consignment_id(self):
        if self.group_id:
            self.group_id.consignment_id = self.consignment_id
        else:
            if self.consignment_id:
                vals = {
                    'consignment_id': self.consignment_id.id,
                    'name': self.consignment_id.name,
                }
            else:
                vals = {}

            pg = self.env['procurement.group'].create(vals)
            self.group_id = pg

    @api.depends('consignment_id')
    def _compute_is_consignment(self):
        for picking in self:
            picking.is_consignment = bool(picking.consignment_id)

    def _action_done(self):
        """
        Override to handle partial deliveries for consignment orders.
        Creates new consignment order lines for moves that are delivered
        but not linked to existing consignment lines, maintaining the same consignment_id.
        """
        res = super()._action_done()
        
        # Handle consignment partial deliveries
        consignment_order_lines_vals = []
        for move in self.move_ids:
            consignment_order = move.picking_id.consignment_id
            # Creates new consignment line only when pickings linked to a consignment order and
            # for moves with qty. done and not already linked to a consignment line.
            if not consignment_order or move.consignment_line_id or not move.picked or not (
                (move.location_dest_id.usage in ['customer', 'transit'] and not move.move_dest_ids)
                or (move.location_id.usage == 'customer' and move.to_refund)
            ):
                continue
                
            product = move.product_id
            quantity = move.quantity
            if move.to_refund:
                quantity *= -1

            # Check if there is already a consignment line for this product to get
            # back its commission information (in case it was manually updated).
            existing_line = consignment_order.order_line_ids.filtered(lambda col: col.product_id == product)
            
            consignment_line_vals = {
                'order_id': consignment_order.id,
                'product_id': product.id,
                'quantity': 0,  # Set to 0 as this is for delivered quantity tracking
                'returned_quantity': 0,
                'stock_move_ids': [(4, move.id, 0)],  # Link the move to this line
            }
            
            # Copy commission information from existing line if available
            if existing_line:
                consignment_line_vals.update({
                    'commission_type': existing_line[0].commission_type,
                    'commission_value': existing_line[0].commission_value,
                })
            
            consignment_order_lines_vals.append(consignment_line_vals)

        # Create new consignment order lines for partial deliveries
        if consignment_order_lines_vals:
            self.env['consigned.order.line'].with_context(skip_procurement=True).create(consignment_order_lines_vals)
        
        return res

    def _log_less_quantities_than_expected(self, moves):
        """
        Log an activity on consignment orders that are linked to moves. The
        note summarizes the real processed quantity and promotes a
        manual action.

        :param dict moves: a dict with a move as key and tuple with
        new and old quantity as value. eg: {move_1 : (4, 5)}
        """

        def _keys_in_groupby(consignment_line):
            """ group by order_id and the user on the order """
            return (consignment_line.order_id, consignment_line.order_id.create_uid)

        def _render_note_exception_quantity(moves_information):
            """ Generate a note with the picking on which the action
            occurred and a summary on impacted quantity that are
            related to the consignment order where the note will be logged.

            :param moves_information dict:
            {'move_id': ['consignment_order_line_id', (new_qty, old_qty)], ..}

            :return: an html string with all the information encoded.
            :rtype: str
            """
            origin_moves = self.env['stock.move'].browse([move.id for move_orig in moves_information.values() for move in move_orig[0]])
            origin_picking = origin_moves.mapped('picking_id')
            values = {
                'origin_moves': origin_moves,
                'origin_picking': origin_picking,
                'moves_information': moves_information.values(),
            }
            return self.env['ir.qweb']._render('sale_consignment_gn_stock.exception_on_picking', values)

        documents = self.sudo()._log_activity_get_documents(moves, 'consignment_line_id', 'DOWN', _keys_in_groupby)
        self._log_activity(_render_note_exception_quantity, documents)

        return super(StockPicking, self)._log_less_quantities_than_expected(moves)

    # Cuando una orden sea confirmada ajusta el stock de ConsignedPartnerStock
    def action_confirm(self):
        super(StockPicking, self).action_confirm()
        if self.is_consignment:
            for picking in self:
                for move in picking.move_ids:
                    # Buscar el registro de ConsignedPartnerStock existente
                    consigned_partner_stock = self.env['consigned.partner.stock'].search([
                        ('product_product_id', '=', move.product_id.id),
                        ('partner_id', '=', self.consignment_id.partner_id.id)
                    ], limit=1)
                    
                    if consigned_partner_stock:
                        # Actualizar la cantidad existente
                        consigned_partner_stock.quantity += move.quantity
                    else:
                        # Crear un nuevo registro
                        self.env['consigned.partner.stock'].create({
                            'product_product_id': move.product_id.id,
                            'product_template_id': move.product_id.product_tmpl_id.id,
                            'quantity': move.quantity,
                            'partner_id': self.consignment_id.partner_id.id,
                        })
    


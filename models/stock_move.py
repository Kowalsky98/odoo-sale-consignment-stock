# -*- coding: utf-8 -*-

from odoo import models, fields, api

class StockMove(models.Model):
    _inherit = 'stock.move'

    consignment_line_id = fields.Many2one(
        'consigned.order.line',
        string='Consignment Line',
        index=True,
        ondelete='set null'
    )

    @api.model
    def _prepare_merge_moves_distinct_fields(self):
        """
        Add consignment_line_id to the list of fields that prevent moves from being merged.
        This ensures that moves linked to different consignment lines remain separate.
        """
        distinct_fields = super(StockMove, self)._prepare_merge_moves_distinct_fields()
        distinct_fields.append('consignment_line_id')
        return distinct_fields

    def _get_source_document(self):
        res = super()._get_source_document()
        return self.sudo().consignment_line_id.order_id or res

    def _assign_picking_post_process(self, new=False):
        """
        Post-process after assigning picking to create message links.
        """
        super(StockMove, self)._assign_picking_post_process(new=new)
        if new:
            picking_id = self.mapped('picking_id')
            consignment_order_ids = self.mapped('consignment_line_id.order_id')
            for consignment_order_id in consignment_order_ids:
                picking_id.message_post_with_source(
                    'mail.message_origin_link',
                    render_values={'self': picking_id, 'origin': consignment_order_id},
                    subtype_xmlid='mail.mt_note',
                )

    def _get_consignment_order_lines(self):
        """
        Return all possible consignment order lines for one stock move.
        Similar to _get_sale_order_lines in sale_stock.
        """
        self.ensure_one()
        return (self + self.browse(self._rollup_move_origs() | self._rollup_move_dests())).consignment_line_id

    def _get_all_related_sm(self, product):
        """
        Override to include consignment-related stock moves.
        """
        return super()._get_all_related_sm(product) | self.filtered(lambda m: m.consignment_line_id.product_id == product)


class ProcurementGroup(models.Model):
    _inherit = 'procurement.group'

    consignment_id = fields.Many2one('consigned.order', 'Consignment Order')


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _get_custom_move_fields(self):
        """
        Add consignment-specific fields to the list of custom move fields.
        This ensures that consignment information is properly propagated to stock moves.
        """
        fields = super(StockRule, self)._get_custom_move_fields()
        fields += ['consignment_line_id', 'partner_id', 'sequence', 'to_refund']
        return fields 
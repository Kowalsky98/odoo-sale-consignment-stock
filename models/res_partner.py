# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)

class ResPartner(models.Model):
    _inherit = 'res.partner'

    consignment_location_for_company_ids = fields.One2many(
        'stock.location',
        'consignment_partner_id',
        string='Consignment Location for Company',
        domain="[('company_id', '=', company_id)]",
        help="Technical field for the dedicated internal consignment location for this partner. Managed by Sale Consignment Stock module.",
    )

    consignment_location_id = fields.Many2one(
        'stock.location',
        string='Consignment Location',
        help="Technical field for the dedicated internal consignment location for this partner. Managed by Sale Consignment Stock module.",
        compute='_compute_consignment_location_id',
    )

    def _compute_consignment_location_id(self):
        """Compute the *consignment_location_id* adapting to the active company in the
        environment.  This allows a single partner to map to different locations per
        multi-company setup.
        """
        current_company_id = self.env.company.id
        for partner in self:
            partner.consignment_location_id = self.env['res.partner.config.consignment'].search([('partner_id', '=', partner.id), ('company_id', '=', current_company_id)], limit=1).location_id

    @api.model_create_multi
    def create(self, vals_list):
        # First, call super to create partners as defined in sale_consignment_gn (and base)
        partners = super(ResPartner, self).create(vals_list)
        # Then, apply stock-specific logic for consignment customers
        for partner in partners:
            if partner.is_consignment_customer and not partner.consignment_location_id:
                self._manage_consignment_location(partner, True)
        return partners

    def _manage_consignment_location(self, partner, create_location):
        """Delegate the creation / archiving of the consignment *stock.location* to the
        helper model ``res.partner.config.consignment`` while ensuring that it is done
        in the right company context.

        :param partner: ``res.partner`` record whose consignment location must be ensured.
        :param bool create_location: When *True* ensure the location exists, when *False*
            archive & detach the existing location (if any).
        """
        ConsignedConfigUser = self.env['res.partner.config.consignment']
        current_company = self.env.company

        # Look for an existing helper row linking the partner & the current company
        loc_company_rec = partner.consignment_location_for_company_ids.filtered(
            lambda l: l.company_id.id == current_company.id
        )

        # Lazy-create the helper row if we actually need to create a location
        if create_location and not loc_company_rec:
            loc_company_rec = ConsignedConfigUser.get_or_create_consignment_location(partner, current_company)

        # Nothing to do if the helper row is still missing (archive call w/o location)
        if not loc_company_rec:
            return

        # Delegate the heavy lifting to the helper model – this keeps the responsibility
        # of manipulating *stock.location* away from the ``res.partner`` model.
        loc_company_rec.create_consignment_location(partner, create_location)

class ResPartnerConfigConsignment(models.Model):
    _inherit = 'res.partner.config.consignment'

    location_id = fields.Many2one('stock.location', string='Location')
    
    def _hook_active_consignment_partner(self, vals):
        """
        Hook to manage the active consignment partner.
        """
        vals = super(ResPartnerConfigConsignment, self)._hook_active_consignment_partner(vals)

        location = self._get_or_create_consignment_location()
        if location:
            self.location_id = location.id
            self.partner_id.consignment_location_id = location.id

        return vals
    
    def _hook_inactive_consignment_partner(self, vals):
        """
        Hook to manage the inactive consignment partner.
        """
        vals = super(ResPartnerConfigConsignment, self)._hook_inactive_consignment_partner(vals)
        self._archive_consignment_location()
        vals['location_id'] = False
        return vals

    def _get_consignment_location_name(self, partner_name):
        return _("%s - Consignment Stock") % partner_name

    def _get_default_consignment_warehouse_stock_loc(self):
        """
        Get the default consignment warehouse stock location for the company.
        If the company has a consigned warehouse, use it, otherwise use the first warehouse found.
        """
        return (self.company_id.consignment_warehouse_id or
            self.env['stock.warehouse'].search([('company_id', '=', self.company_id.id)], limit=1))
        
    def _get_or_create_consignment_location(self):
        """
        Get or create the consignment location for the partner.
        """
        location = self._get_consignment_location()
        if not location:
            location = self._create_consignment_location()
        return location
    
    def _get_consignment_location(self):
        """
        Get the consignment location for the partner.
        Check if the location is active and not archived.
        If the location is archived, unarchive it.
        """
        location = self.env['stock.location'].with_context(active_test=False).search([('consignment_partner_id', '=', self.partner_id.id), ('company_id', '=', self.company_id.id)], limit=1)
        if location and not location.active:
            location.sudo().action_unarchive()
        return location

    def _create_consignment_location(self):
        """
        Create a new consignment location for the partner.
        """
        parent_stock_loc = self._get_default_consignment_warehouse_stock_loc()
        location_name = self._get_consignment_location_name(self.partner_id.name)

        new_location_vals = {
            'name': location_name,
            'usage': 'internal',
            'consignment_partner_id': self.partner_id.id, # Specific link for consignment logic
            'company_id': self.company_id.id,
            'location_id': parent_stock_loc.id, # Parent is the stock loc of CNSGN warehouse
            'is_consignment_location': True, # Flag it as our special type
            'active': True,
        }
        return self.env['stock.location'].create(new_location_vals)

    def _archive_consignment_location(self):
        """
        Archive the consignment location for the partner.
        """
        location_to_archive = self.partner_id.consignment_location_id
        if location_to_archive:
            # Check for stock before archiving (use current user context for search)
            quants = self.env['stock.quant'].search([
                ('location_id', '=', location_to_archive.id),
                ('quantity', '>', 0)
            ])
            if quants:
                raise UserError(_(
                    "Cannot disable consignment for partner '%s' or archive their consignment location '%s' because it still contains stock."
                ) % (self.partner_id.name, location_to_archive.complete_name))

            active_child_locations = self.env['stock.location'].search_count([('location_id', '=', location_to_archive.id), ('active', '=', True)])
            if active_child_locations:
                raise UserError(_(
                    "Cannot archive consignment location '%s' because it has active child locations."
                ) % location_to_archive.complete_name)

            location_to_archive.sudo().action_archive() # Archive with sudo
            self.partner_id.sudo().consignment_location_id = False 
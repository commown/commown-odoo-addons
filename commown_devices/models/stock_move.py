import logging

from odoo import _, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StockMove(models.Model):
    _inherit = "stock.move"

    contract_id = fields.Many2one("contract.contract", string="Contract")

    def _action_confirm(self, merge=True, merge_into=False):
        """Override the method so moves are merged or not depending on the context"""

        if self.env.context.get("dont_merge_moves", False):
            merge = False

        return super()._action_confirm(merge=merge, merge_into=merge_into)

    def _action_done(self, *args, **kwargs):
        """Overrride the method to trigger update_lot_contract method"""

        res = super()._action_done(*args, **kwargs)
        self.update_lot_contract()
        return res

    def _set_lot_contract(self, lots, contract, **kwargs):
        "Set the contract on the provided lots."
        lots.update({"contract_id": contract})

    def _unset_lot_contract(self, lots, contract, location_dest, **kwargs):
        "Remove the contract from the provided lots and reset the grade if needed"
        attrs = {"contract_id": False}
        if location_dest != self.env.ref(
            "commown_devices.stock_location_contract_transfer"
        ):
            attrs["grade_id"] = False
        lots.update(attrs)

    def update_lot_contract(self):
        """If the move is associated with a contract create or delete relation
        between lot and contract depending on the move destination.
        """
        no_raise = self.env.context.get("no_raise_in_update_lot_contract", False)

        def _error(rec, err_msg):
            err_args = {
                "move_id": rec.id,
                "picking_id": rec.picking_id.id,
                "contract_id": rec.contract_id.id,
                "lot_contract_id": rec.mapped("move_line_ids.lot_id.contract_id").ids,
            }
            if no_raise:
                _logger.error(err_msg, err_args)
            else:
                raise UserError(err_msg % err_args)

        for rec in self:
            lots = rec.mapped("move_line_ids.lot_id")
            if not lots:
                continue

            contract = rec.contract_id
            if contract:
                if len(lots.mapped("contract_id")) > 1:
                    msg = _("More than one contract on move %s lots")
                    _logger.warning(msg, rec.id)

                contract_loc = contract.partner_id.get_customer_locations(
                    contract.stock_ownership
                )

                if not contract_loc:
                    _error(
                        rec, "No contract location for contract (id: %(contract_id)s)"
                    )

                if rec.location_dest_id.has_partner_child_of(contract_loc):
                    self._set_lot_contract(lots, rec.contract_id)

                elif rec.location_id.has_partner_child_of(contract_loc):
                    if lots.mapped("contract_id") != contract:
                        msg = _(
                            "Inconsistent move (id: %(move_id)s, picking id:"
                            " %(picking_id)s) contract (id: %(contract_id)s) and lot"
                            " contract (id: %(lot_contract_id)s)"
                        )
                        _error(rec, msg)

                    attrs = {"contract_id": False}
                    if rec.location_dest_id != self.env.ref(
                        "commown_devices.stock_location_contract_transfer"
                    ):
                        attrs["grade_id"] = False
                    self._unset_lot_contract(
                        lots, rec.contract_id, rec.location_dest_id
                    )

                else:
                    msg = _(
                        "Inconsistent locations between move (id: %(move_id)s, picking"
                        " id: %(picking_id)s) and contract (id: %(contract_id)s)"
                    )
                    _error(rec, msg)
            else:
                lots.write({"contract_id": False})

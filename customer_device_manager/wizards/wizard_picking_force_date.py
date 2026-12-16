from odoo import _, models


class DeviceMgmtForcePickingDateWizard(models.TransientModel):
    _inherit = "force.picking.date.wizard"

    def execute(self):
        lot_assignment = self.concerned_lot.device_assignment_ids
        current_lot_location = self.get_current_lot_quant().location_id

        res = super().execute()
        new_lot_location = self.get_current_lot_quant().location_id

        if lot_assignment and (current_lot_location != new_lot_location):
            view = self.env.ref(
                "customer_device_manager.view_force_picking_date_wizard_new_assign"
            )
            res = {
                "name": _("Picking Date Editing Result"),
                "res_id": self.id,
                "view_mode": "form",
                "res_model": "force.picking.date.wizard",
                "view_id": view.id,
                "target": "new",
                "type": "ir.actions.act_window",
                "context": {"lot_assignment_ids": lot_assignment.ids},
            }

        return res

    def view_lot_assignments(self):
        lot_assignment_ids = self.env.context.get("lot_assignment_ids")
        action = {
            "view_mode": "tree,form",
            "res_model": "customer_device_manager.device_assignment",
            "view_id": False,
            "type": "ir.actions.act_window",
            "context": self.env.context,
            "domain": [("id", "in", lot_assignment_ids)],
        }

        return action

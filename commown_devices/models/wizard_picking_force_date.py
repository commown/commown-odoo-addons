from odoo import Command, api, fields, models


class ForcePickingDateWizardLine(models.TransientModel):
    _name = "force.picking.date.wizard.line"
    _description = "Wizard line to edit/delete moves"

    wizard_id = fields.Many2one("force.picking.date.wizard")

    ## Readonly fields
    move_line_id = fields.Many2one("stock.move.line", required=True)

    orig_location = fields.Many2one(related="move_line_id.location_id")
    dest_location = fields.Many2one(related="move_line_id.location_dest_id")

    picking_id = fields.Many2one(related="move_line_id.move_id.picking_id")


class ForcePickingDateWizard(models.TransientModel):
    _name = "force.picking.date.wizard"
    _description = "Wizard to edit/delete moves"

    def _default_concerned_lot(self):
        active_id = self.env.context.get("active_id", False)
        lot = self.env["stock.lot"].browse(active_id).exists()
        lot.ensure_one()

        return lot

    concerned_lot = fields.Many2one(
        "stock.lot", required=True, readonly=True, default=_default_concerned_lot
    )

    wizard_line_ids = fields.One2many(
        "force.picking.date.wizard.line",
        inverse_name="wizard_id",
        compute="_compute_wizard_lines",
        store=True,
        readonly=False,
    )

    @api.depends("concerned_lot")
    def _compute_wizard_lines(self):
        for wiz in self:
            all_move_lines = self.env["stock.move.line"].search(
                [
                    ("lot_id", "=", wiz.concerned_lot.id),
                    ("move_id.picking_id", "!=", False),
                    ("state", "=", "done"),
                ]
            )
            wiz.wizard_line_ids = [
                Command.create({"move_line_id": ml.id}) for ml in all_move_lines
            ]

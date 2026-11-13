from odoo import Command, api, fields, models


class ForcePickingDateWizardLine(models.TransientModel):
    _name = "force.picking.date.wizard.line"

    wizard_id = fields.Many2one("force.picking.date.wizard")

    ## Readonly fields
    picking_id = fields.Many2one("stock.picking", readonly=True, required=True)

    orig_location = fields.Many2one(
        "stock.location", string="From", compute="_compute_locations"
    )
    dest_location = fields.Many2one(
        "stock.location", string="To", compute="_compute_locations"
    )

    def get_lot_move_line(self):
        return self.picking_id.move_line_ids.filtered_domain(
            [("lot_id", "=", self.wizard_id.concerned_lot.id)]
        )

    @api.depends("picking_id")
    def _compute_locations(self):
        for line in self:
            move_line = line.get_lot_move_line()
            line.orig_location = move_line.location_id
            line.dest_location = move_line.location_dest_id


class ForcePickingDateWizard(models.TransientModel):
    _name = "force.picking.date.wizard"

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
            all_picks = (
                self.env["stock.move.line"]
                .search([("lot_id", "=", wiz.concerned_lot.id), ("state", "=", "done")])
                .mapped("move_id.picking_id")
            )
            wiz.wizard_line_ids = [
                Command.create({"picking_id": pick.id}) for pick in all_picks
            ]

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

from .common import _force_picking_date


class ForcePickingDateWizardLine(models.TransientModel):
    _name = "force.picking.date.wizard.line"

    wizard_id = fields.Many2one("force.picking.date.wizard")

    ## Readonly fields
    move_line_id = fields.Many2one("stock.move.line", required=True)

    orig_location = fields.Many2one(related="move_line_id.location_id")
    dest_location = fields.Many2one(related="move_line_id.location_dest_id")

    picking_id = fields.Many2one(related="move_line_id.move_id.picking_id")

    reference = fields.Reference(
        string="Related transfer",
        compute="_compute_line_reference",
        selection="_selection_model",
    )

    APPLICABLE_MODELS = ["stock.picking", "stock.scrap"]

    @api.model
    def _selection_model(self):
        return [
            (x, _(self.env[x]._description))
            for x in self.APPLICABLE_MODELS
            if x in self.env
        ]

    @api.depends("move_line_id")
    def _compute_line_reference(self):
        for line in self:
            ml = line.move_line_id
            if line.picking_id:
                pick_id = line.picking_id.id
                line.reference = f"stock.picking,{pick_id}"
            elif ml.move_id.scrapped and ml.move_id.scrap_ids:
                scrap_id = ml.move_id.scrap_ids.id
                line.reference = f"stock.scrap,{scrap_id}"

    ## Editable fields
    is_editable = fields.Boolean(compute="_compute_is_editable")

    @api.depends("picking_id")
    def _compute_is_editable(self):
        for line in self:
            is_editable = True

            all_pick_move_lines = line.picking_id.move_line_ids
            if len(all_pick_move_lines.lot_id) != 1:
                is_editable = False

            if line.dest_location.scrap_location:
                is_editable = False

            line.is_editable = is_editable

    current_date = fields.Datetime(
        "Current date", related="move_line_id.date", store=True
    )
    new_date = fields.Datetime()

    is_date_different = fields.Boolean(compute="_compute_is_date_different")

    @api.depends("new_date")
    def _compute_is_date_different(self):
        for line in self:
            line.is_date_different = (
                line.new_date and line.new_date != line.current_date
            )

    to_delete = fields.Boolean("Delete picking")

    @api.constrains("new_date", "to_delete")
    def _check_editable_fields(self):
        for line in self:
            if not line.is_editable and (line.is_date_different or line.to_delete):
                raise UserError(_("This picking cannot be edited."))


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

    @api.constrains("concerned_lot")
    def _check_concerned_lot_reservation_status(self):
        for wiz in self:
            quants = self.env["stock.quant"].search(
                [
                    ("lot_id", "=", wiz.concerned_lot.id),
                    ("reserved_quantity", ">", 0),
                ]
            )
            if quants:
                pickings = (
                    self.env["stock.move.line"]
                    .search(
                        [
                            ("lot_id", "=", wiz.concerned_lot.id),
                            ("state", "not in", ("cancel", "done")),
                        ]
                    )
                    .mapped("move_id.picking_id")
                )
                raise UserError(
                    _(
                        "The device lot %(lot_name)s is currently reserved by"
                        "the following picking(s): %(picking_names)s. Please "
                        "cancel or confirm these before modifying the device history.",
                        lot_name=self.concerned_lot.name,
                        picking_names=", ".join(pickings.mapped("name")),
                    )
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
                [("lot_id", "=", wiz.concerned_lot.id), ("state", "=", "done")]
            )
            wiz.wizard_line_ids = [
                Command.create({"move_line_id": ml.id}) for ml in all_move_lines
            ]

    is_history_coherent = fields.Boolean(
        "Coherent history", compute="_compute_is_history_coherent"
    )

    @api.depends("wizard_line_ids.new_date", "wizard_line_ids.to_delete")
    def _compute_is_history_coherent(self):
        coherent = True
        prev_loc = self.env["stock.location"]

        lines_to_delete = self.wizard_line_ids.filtered("to_delete")
        wizard_history = sorted(
            self.wizard_line_ids - lines_to_delete,
            key=lambda k: k["new_date"] or k["current_date"],
        )

        for line in wizard_history:
            if prev_loc and prev_loc != line.orig_location:
                coherent = False
                break
            prev_loc = line.dest_location

        self.is_history_coherent = coherent

    def execute(self):
        if not self.is_history_coherent:
            raise UserError(
                _(
                    "The described device history is incoherent -"
                    " please fix it before applying the changes."
                )
            )
        self._check_concerned_lot_reservation_status()

        def sql_delete(obj):
            query = "DELETE FROM %s WHERE id IN %%s" % obj._table
            self.env.cr.execute(query, (tuple(obj.ids),))

        to_delete = self.wizard_line_ids.filtered("to_delete")
        if to_delete:
            sql_delete(to_delete.move_line_id.move_id)
            sql_delete(to_delete.move_line_id.picking_id)
            sql_delete(to_delete.move_line_id)
            to_delete.unlink()

        pickings_to_edit = self.wizard_line_ids.filtered("is_date_different")
        for line in pickings_to_edit:
            self.env.cr.execute(
                "UPDATE stock_picking SET scheduled_date = %s WHERE id = %s",
                (str(line.new_date), line.picking_id.id),
            )
            _force_picking_date(line.picking_id, line.new_date)

        # Quantities management
        lot_quant = self.env["stock.quant"].search(
            [
                ("lot_id", "=", self.concerned_lot.id),
                ("quantity", ">", 0),
            ]
        )

        last_line = sorted(
            self.wizard_line_ids, key=lambda k: k["new_date"] or k["current_date"]
        )[-1]

        if lot_quant.location_id != last_line.dest_location:
            lot_quant.location_id = last_line.dest_location
            lot_quant.in_date = last_line.new_date or last_line.current_date

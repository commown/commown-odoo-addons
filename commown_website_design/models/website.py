from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CommownDesignWebsite(models.Model):
    _inherit = "website"

    hotline_number = fields.Char(inverse="_inverse_hotline_number")
    publish_hotline_number = fields.Boolean()

    @api.constrains("publish_hotline_number")
    def check_hotline_number_is_ok_before_publish(self):
        "A hotline number is required before publishing hotline header"
        for site in self:
            if site.publish_hotline_number and not site.hotline_number:
                raise UserError(_("Please set a hotline number before publishing it."))

    def _inverse_hotline_number(self):
        "Auto-unpublish hotline header if hotline number is emptied"
        for site in self:
            if not site.hotline_number:
                site.publish_hotline_number = False

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class Contract(models.Model):
    _inherit = "contract.contract"

    netinstaller_feature_value_change_ids = fields.One2many(
        string="Netinstaller feature value changes",
        comodel_name="commown_netinstaller.feature.value.contractual_change",
        inverse_name="contract_id",
    )

    netinstaller_consolidated_feature_value_ids = fields.One2many(
        string="Netinstaller consolidated feature values (today)",
        comodel_name="commown_netinstaller.feature.value",
        compute="_compute_netinstaller_consolidated_feature_value_ids",
    )

    @api.depends("netinstaller_feature_value_change_ids")
    def _compute_netinstaller_consolidated_feature_value_ids(self):
        for record in self:
            record.netinstaller_consolidated_feature_value_ids = (
                record._netinstaller_feature_values()
            )

    def _netinstaller_feature_values(self, date=None):
        self.ensure_one()

        if date is None:
            date = fields.Date.context_today(self)

        # Feature values:
        value_by_feature = {}

        # - from product
        product = self.get_main_rental_line(_raise=False).sale_order_line_id.product_id
        if len(product) == 1:
            value_by_feature = {
                v.feature_id: v
                for v in product.cumulated_netinstaller_feature_value_ids
            }

        # - from contractual changes
        changes = {}
        for change in self.netinstaller_feature_value_change_ids.filtered(
            lambda c: c.date <= date
        ):
            feature = change.feature_value_id.feature_id
            changes.setdefault(feature, [])
            changes[feature].append(change)

        for feature, _changes in changes.items():
            value_by_feature[feature] = max(
                _changes, key=lambda c: c.date
            ).feature_value_id

        result = self.env["commown_netinstaller.feature.value"]
        for feature_value in value_by_feature.values():
            result |= feature_value

        return result

    def netinstaller_specs(self, date=None):
        self.ensure_one()

        if not self.env.user.has_group("commown_netinstaller.group_netinstaller_user"):
            raise AccessError(
                _("You are not allowed to call the netinstaller specs controller.")
            )

        feature_values = self.sudo()._netinstaller_feature_values(date)
        result = {fv.feature_id.name: fv.typed_value() for fv in feature_values}

        # Post install scripts:
        result["post_install_scripts"] = [
            {
                "fetch_method": "git",
                "git_clone_url": script.git_clone_url,
                "git_branch_name": script.git_branch_name,
                "cmd": script.cmd,
            }
            for script in self.sudo().partner_id.netinstaller_post_install_scripts()
        ]

        # Encryption:
        partner = self.sudo().commercial_partner_id
        if partner.netinstaller_encryption_method:
            result["encryption"] = {"method": partner.netinstaller_encryption_method}
            master_key_url = partner.netinstaller_encryption_master_key_url
            if master_key_url:
                result["encryption"].update(
                    {
                        "master_key_url": master_key_url,
                        "master_key_fetch_method": "passbolt",
                    }
                )

        return result

import json
import logging
from base64 import b64encode
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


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

    @api.model
    def netinstaller_specs(self, serial, date=None):
        """Return the netinstaller specs of the given device's
        contract if that device has a suitable preparation entity.
        (see _netinstaller_preparation_entity dosctring for details)

        Note that the preparation entity must have a 'contract_id'
        field pointing to the rental contract for which the device is
        being prepared.
        """

        preparation_entity = self._netinstaller_preparation_entity(serial)
        return preparation_entity.netinstaller_contract()._netinstaller_specs(date=date)

    @api.model
    def _netinstaller_preparation_entity(self, serial):
        """Return the preparation entity of the device with given serial

        The preparation entity is determined using system config parameters:

        - commown_netinstaller.preparation_model names its model

        - commown_netinstaller.preparation_domain is evaluated to a
          domain of above-mentionned model with "serial" being a
          variable available in the evaluation context.

        A typical example is:

        - for the model: a project.task or a mrp.workorder

        - for the domain:

          * project.task: "[('name', '=', serial), ('stage_id.name', '=', 'Preparation')]"
          * mrp.workorder: "[('finished_lot_id.name', '=', serial)]"

        Note that a result will be returned only if its length is 1,
        otherwise a UserError is raised.

        """

        _get_param = self.env["ir.config_parameter"].sudo().get_param
        model = _get_param("commown_netinstaller.preparation_model", "project.task")
        domain = safe_eval(
            _get_param("commown_netinstaller.preparation_domain"),
            {"serial": serial},
        )
        preparation_entities = self.env[model].sudo().search(domain)
        if len(preparation_entities) == 1:
            return preparation_entities
        else:
            raise UserError(
                _("Netinstaller domain %(domain)r returned %(nb)d entities")
                % {"domain": domain, "nb": len(preparation_entities)},
            )

    def _netinstaller_specs(self, date=None):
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

    @api.model
    def netinstaller_results(self, serial, results):
        if not self.env.user.has_group("commown_netinstaller.group_netinstaller_user"):
            raise AccessError(
                _("You are not allowed to call the netinstaller results controller.")
            )

        preparation_entity = self._netinstaller_preparation_entity(serial)
        content = json.dumps(results, indent=2)
        now = fields.Datetime.context_timestamp(preparation_entity, datetime.utcnow())
        time_format = "%Y-%m-%d_%H:%M"

        self.env["ir.attachment"].sudo().create(
            {
                "datas": b64encode(bytes(content, "utf-8")).decode("ascii"),
                "res_model": preparation_entity._name,
                "res_id": preparation_entity.id,
                "name": f"netinstaller_report_{now.strftime(time_format)}.json",
            }
        )

        if meth := getattr(
            preparation_entity.sudo(), "netinstaller_post_results", None
        ):  # pragma: no branch
            meth()

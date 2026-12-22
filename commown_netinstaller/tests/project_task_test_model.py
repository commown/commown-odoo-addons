from odoo import fields, models


class TestProjectTask(models.Model):
    "Add a contract_id field for testing without adding dependencies"

    _inherit = "project.task"  # pylint: disable=consider-merging-classes-inherited

    contract_id = fields.Many2one("contract.contract")

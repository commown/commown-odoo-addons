import re

from odoo import _, models
from odoo.exceptions import UserError

SO_RE = re.compile(r"\[(SO[0-9\-]+)")


class ProjectTask(models.Model):
    _inherit = "project.task"

    def netinstaller_contract(self):
        self.ensure_one()

        contract = self.env["contract.contract"]
        if re_match := SO_RE.search(self.name):
            contract = contract.search([("name", "=", re_match.group(1))])

        if len(contract) != 1:
            raise UserError(
                _("Cannot find contract from task id %(task_id)s named '%(task_name)s'")
                % {"task_id": self.id, "task_name": self.name}
            )
        else:
            return contract

    def netinstaller_post_results(self):
        if self.project_id and self.stage_id:
            next_stage = self.env["project.task.type"].search(
                [
                    ("project_ids", "=", self.project_id.id),
                    ("sequence", ">", self.stage_id.sequence),
                ],
                order="sequence",
                limit=1,
            )
            self.stage_id = next_stage.id

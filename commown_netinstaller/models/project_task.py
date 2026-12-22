from odoo import models


class ProjectTask(models.Model):
    _inherit = "project.task"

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

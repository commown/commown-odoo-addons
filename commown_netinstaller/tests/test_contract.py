import json
from base64 import b64decode
from datetime import timedelta

from freezegun import freeze_time
from odoo_test_helper import FakeModelLoader

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form

from .common import NetinstallerContractBasedTC


class NetinstallerContractTC(NetinstallerContractBasedTC):
    "Contract-related unit tests"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # Load custom project task model
        cls.loader = FakeModelLoader(cls.env, cls.__module__)
        cls.loader.backup_registry()
        from .project_task_test_model import TestProjectTask

        cls.loader.update_registry((TestProjectTask,))

        cls.netinstaller_user = cls.env.ref("base.demo_user0")
        cls.netinstaller_user.groups_id |= cls.lref("group_netinstaller_user")

        # Check test prerequisite
        assert cls.env.ref("base.group_user") not in cls.netinstaller_user.groups_id

        cls.preparation_task = cls.env["project.task"].create(
            {
                "name": "Preparation: myserial",
                "contract_id": cls.contract.id,
                "project_id": cls.env.ref("project.project_project_1").id,
                "stage_id": cls.env.ref("project.project_stage_0").id,
            }
        )

    @classmethod
    def tearDownClass(cls):
        cls.loader.restore_registry()
        return super().tearDownClass()

    def test_contract_without_main_rental_line(self):
        "Older contracts without a main rental line shouldn't crash upon accessing them"
        contract = self.env["contract.contract"].create(
            {
                "name": "Dummy old contract",
                "partner_id": self.partner.id,
                "date_start": "2018-01-01",
                "contract_line_ids": [Command.create({"name": "Dummy cline"})],
            }
        )
        self.assertFalse(contract.netinstaller_consolidated_feature_value_ids)

        # Assigning netinstaller values through changes
        contract.write(
            {
                "netinstaller_feature_value_change_ids": [
                    Command.create({"feature_value_id": self.lref("ram-16").id}),
                    Command.create({"feature_value_id": self.lref("nv").id}),
                ]
            }
        )

        self.assertEqual(
            contract.netinstaller_consolidated_feature_value_ids,
            (self.lref("ram-16") | self.lref("nv")),
        )

    def specs_as_netinstaller_user(self, date=None):
        "Get contract specs as a user who is in the netinstaller user group"
        contract_model = self.env["contract.contract"].with_user(self.netinstaller_user)
        return contract_model.netinstaller_specs("myserial", date=date)

    def test_contract_netinstaller_specs_default(self):
        self.assertEqual(
            self.specs_as_netinstaller_user(),
            {
                "RAM": 8,
                "MODEL": "NV4XMB,ME,MZ",
                "post_install_scripts": [
                    {
                        "fetch_method": "git",
                        "git_clone_url": "https://gitlab.com/commown/grantees/install",
                        "git_branch_name": "main",
                        "cmd": "./commownScript.sh -u",
                    }
                ],
            },
        )

    def test_contract_netinstaller_specs_no_preparation_entity(self):
        self.preparation_task.name = "dummy name"
        with self.assertRaises(UserError) as err:
            self.specs_as_netinstaller_user()
        self.assertEqual(
            "Netinstaller domain [('name', '=', 'Preparation: myserial')] returned 0 entities",
            str(err.exception),
        )

    def test_contract_netinstaller_specs_access_error(self):
        self.netinstaller_user.groups_id -= self.env.ref(
            "commown_netinstaller.group_netinstaller_user"
        )
        with self.assertRaises(AccessError) as err:
            self.specs_as_netinstaller_user()
        self.assertEqual(
            "You are not allowed to call the netinstaller specs controller.",
            str(err.exception),
        )

    def test_contract_netinstaller_specs_custom_script(self):
        self.partner.commercial_partner_id.write(
            {
                "netinstaller_exec_default_script": False,
                "netinstaller_scripts": [
                    Command.link(self.lref("custom_post_install_script").id)
                ],
            }
        )

        self.assertEqual(
            self.specs_as_netinstaller_user(),
            {
                "RAM": 8,
                "MODEL": "NV4XMB,ME,MZ",
                "post_install_scripts": [
                    {
                        "fetch_method": "git",
                        "git_clone_url": "https://git.commown.coop/myscript",
                        "git_branch_name": "main",
                        "cmd": "./launch.sh",
                    }
                ],
            },
        )

    def test_contract_netinstaller_specs_contractual_changes(self):
        change_date = self.contract.date_start + timedelta(days=15)
        self.env["commown_netinstaller.feature.value.contractual_change"].create(
            {
                "contract_id": self.contract.id,
                "date": change_date,
                "feature_value_id": self.lref("ram-16").id,
            }
        )

        date_before = self.contract.date_start + timedelta(days=14)
        self.assertEqual(self.specs_as_netinstaller_user(date_before)["RAM"], 8)

        date_after = self.contract.date_start + timedelta(days=15)
        self.assertEqual(self.specs_as_netinstaller_user(date_after)["RAM"], 16)

    def test_compute_consolidated_feature_values_through_changes_edition(self):
        """When editing feature changes from contract form, the
        netinstaller_consolidated_feature_value_ids field must automatically update
        without a crash.
        """

        # Journal is required, so we need one to be able to save the contract form:
        self.contract.journal_id = self.env["account.journal"].create(
            {
                "name": "Customer journal",
                "code": "RC",
                "company_id": self.env.company.id,
                "type": "bank",
            }
        )

        # Add a feature change beforehand, that will be removed in the contract
        # edition form to test the netinstaller_consolidated_feature_value_ids field
        # computation:
        self.env["commown_netinstaller.feature.value.contractual_change"].create(
            {
                "contract_id": self.contract.id,
                "date": "2000-01-01",  # in the past
                "feature_value_id": self.lref("ram-16").id,
            }
        )

        self.assertIn(
            self.lref("ram-16"),
            self.contract.netinstaller_consolidated_feature_value_ids,
        )

        # Perform the actual form edition
        form_view = self.lref("contract_contract_customer_form_view")
        with Form(self.contract, view=form_view) as contract_form:
            contract_form.netinstaller_feature_value_change_ids.remove(0)
            contract_form.save()

        self.assertNotIn(
            self.lref("ram-16"),
            self.contract.netinstaller_consolidated_feature_value_ids,
        )

    def test_encryption(self):
        partner = self.contract.commercial_partner_id

        partner.netinstaller_encryption_method = "luks"
        self.assertEqual(
            self.specs_as_netinstaller_user().get("encryption"),
            {"method": "luks"},
        )

        partner.netinstaller_encryption_master_key_url = "https://key.priv/mykey"
        self.assertEqual(
            self.specs_as_netinstaller_user().get("encryption"),
            {
                "method": "luks",
                "master_key_url": "https://key.priv/mykey",
                "master_key_fetch_method": "passbolt",
            },
        )

    def results_as_netinstaller_user(self):
        contract_model = self.env["contract.contract"].with_user(self.netinstaller_user)
        return contract_model.netinstaller_results("myserial", {"done": True})

    def _task_attachments(self):
        self.preparation_task._compute_attachment_ids()
        return self.preparation_task.attachment_ids

    def test_netinstaller_results_ok(self):
        self.netinstaller_user.partner_id.tz = "Europe/Paris"

        before_attachments = self._task_attachments()
        with freeze_time("2026-12-22 14:00:00"):
            self.results_as_netinstaller_user()
        new_attachments = self._task_attachments() - before_attachments

        self.assertEqual(len(new_attachments), 1)
        self.assertEqual(new_attachments.mimetype, "application/json")
        self.assertEqual(json.loads(b64decode(new_attachments.datas)), {"done": True})
        self.assertEqual(
            new_attachments.name, "netinstaller_report_2026-12-22_15:00.json"
        )
        self.assertEqual(
            self.preparation_task.stage_id, self.env.ref("project.project_stage_1")
        )

    def test_netinstaller_results_access_error(self):
        self.netinstaller_user.groups_id -= self.env.ref(
            "commown_netinstaller.group_netinstaller_user"
        )
        with self.assertRaises(AccessError) as err:
            self.results_as_netinstaller_user()
        self.assertEqual(
            "You are not allowed to call the netinstaller results controller.",
            str(err.exception),
        )

    def test_netinstaller_results_no_current_stage(self):
        self.preparation_task.stage_id = False

        before_attachments = self._task_attachments()
        self.results_as_netinstaller_user()
        self.assertTrue(self._task_attachments() - before_attachments)

        self.assertFalse(self.preparation_task.stage_id)

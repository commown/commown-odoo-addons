from odoo.exceptions import UserError

from .common import NetinstallerContractBasedTC


class NetinstallerProjectTaskTC(NetinstallerContractBasedTC):
    "Project task related unit tests"

    def test_netinstaller_contract_ok(self):
        self.assertEqual(self.preparation_task.netinstaller_contract(), self.contract)

    def checkCannotFindContract(self, name):
        self.preparation_task.name = name

        with self.assertRaises(UserError) as err:
            self.assertEqual(
                self.preparation_task.netinstaller_contract(), self.contract
            )

        self.assertTrue(
            err.exception.args[0].startswith("Cannot find contract from task")
        )

    def test_netinstaller_contract_format_error(self):
        self.checkCannotFindContract("dummy")

    def test_netinstaller_contract_no_contract_error(self):
        self.checkCannotFindContract("[SO00000-00]")

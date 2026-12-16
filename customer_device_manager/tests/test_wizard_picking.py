from datetime import datetime, timedelta

from odoo.addons.commown_devices.tests.test_common import create_stock_location
from odoo.addons.commown_devices.tests.test_wizard_picking_force_date import (
    WizardForcePickingDateBase,
)

from .test_device_assignment import DeviceAssignmentBaseTC


class DeviceAssignPickingWizTC(DeviceAssignmentBaseTC, WizardForcePickingDateBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("stock.picking_type_internal").reservation_method = "manual"

        cls.loc_a = create_stock_location(cls, "Location A")
        cls.loc_b = create_stock_location(cls, "Location B")
        cls.loc_c = create_stock_location(cls, "Location C")

        cls.quant = cls.env["stock.quant"].create(
            {
                "product_id": cls.lot.product_id.id,
                "lot_id": cls.lot.id,
                "location_id": cls.loc_a.id,
                "quantity": 1,
            }
        )

        cls.base_date = datetime.now()
        cls.picking_1 = cls._create_and_validate_picking(
            cls.lot, cls.loc_a, cls.loc_b, cls.base_date
        )
        cls.picking_2 = cls._create_and_validate_picking(
            cls.lot, cls.loc_b, cls.loc_c, cls.base_date + timedelta(days=1)
        )

    def test_wizard_lot_assignment_same_destination(self):
        "With the same final destination, no warning regarding device assignments should be displayed"
        self.create_assignment()

        self._generate_force_picking_date_wiz(self.lot)
        self._set_date_on_wiz_line(self.picking_2, self.base_date + timedelta(days=6))
        exec_res = self.wizard.execute()

        self.assertFalse(exec_res)

    def test_wizard_lot_assignment_new_destination(self):
        "With a new final destination, a warning regarding device assignments should pop up"
        assignment = self.create_assignment()

        self._generate_force_picking_date_wiz(self.lot)
        self._set_to_delete_on_wiz_line(self.picking_2, True)
        exec_res = self.wizard.execute()

        self.assertTrue(exec_res)

        ctx = exec_res.get("context")
        action = self.wizard.with_context(**ctx).view_lot_assignments()
        self.assertEqual(action["domain"], [("id", "in", assignment.ids)])

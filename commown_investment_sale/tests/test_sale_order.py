from odoo.tests import tagged

from odoo.addons.product_rental.tests.common import RentalSaleOrderTC


@tagged("-at_install", "post_install")
class SaleOrderTC(RentalSaleOrderTC):
    def setUp(self):
        super().setUp()
        partner = self.env.ref("base.partner_demo_portal")
        self.user = partner.user_ids
        self.so = self.create_sale_order(partner)

        equity = self.env["product.product"].create(
            {
                "name": "Investment test product",
                "is_equity": True,
                "equity_type": "invest",
                "list_price": 60.0,
            }
        )
        self.so.update({"order_line": [self._oline(equity)]})

    def test_investment_followup_card_creation(self):
        project = self.env.ref("commown_investment_sale.investment_followup_project")
        self.assertFalse(project.task_count)

        # Simulate website sale confirm
        backend_user = self.env.ref("base.user_demo")
        self.so.with_user(backend_user).action_confirm()

        self.assertEqual(project.task_count, 1)
        self.assertIn(self.so.name, project.task_ids.description)
        self.assertIn("Investment test product", project.task_ids.description)

        self.assertEqual(backend_user, project.task_ids.create_uid)

    def test_investment_followup_card_creation_portal_user(self):
        project = self.env.ref("commown_investment_sale.investment_followup_project")
        self.assertFalse(project.task_count)

        # Simulate website sale confirm
        self.so.with_user(self.user).sudo().action_confirm()

        self.assertEqual(project.task_count, 1)
        self.assertIn(self.so.name, project.task_ids.description)
        self.assertIn("Investment test product", project.task_ids.description)

        root_user = self.env.ref("base.user_root")
        self.assertEqual(root_user, project.task_ids.create_uid)

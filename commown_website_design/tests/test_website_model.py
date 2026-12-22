from odoo.exceptions import UserError
from odoo.tests import TransactionCase


class CommownDesignWebsiteModelTC(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref("website.default_website")

    def test_hotline_publish_ko_empty_number(self):
        "Publishing the hotline header without a number should not be possible"
        self.website.hotline_number = False

        with self.assertRaises(UserError) as exc:
            self.website.publish_hotline_number = True

        self.assertIn("set a hotline number", exc.exception.args[0])

    def test_hotline_number_auto_unpublish(self):
        "Hotline header should be unpublished upon emptying the hotline number"
        self.website.hotline_number = "+33 (0)1 23 45 67 89"
        self.website.publish_hotline_number = True

        self.website.hotline_number = False
        self.assertFalse(self.website.publish_hotline_number)

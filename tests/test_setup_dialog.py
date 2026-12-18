"""The Setup dialog."""

import unittest

from tests import APP  # noqa: F401

from PyQt6.QtWidgets import QFormLayout

from chat.settings import Settings
from chat.setup_dialog import SetupDialog


class SetupDialogTests(unittest.TestCase):
    def test_fields_take_the_width_on_every_platform(self):
        """macOS's form default keeps fields at their minimum width (the callsign box cut
        its hint short), so every form says to grow them, whatever the platform."""
        dlg = SetupDialog(Settings(), "")
        self.addCleanup(dlg.deleteLater)
        forms = dlg.findChildren(QFormLayout)
        self.assertEqual(len(forms), 5)
        for form in forms:
            self.assertEqual(form.fieldGrowthPolicy(), QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)


if __name__ == "__main__":
    unittest.main()

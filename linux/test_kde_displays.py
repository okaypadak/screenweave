import json
import unittest
from unittest.mock import patch
import kde_displays


class KdeDisplaysTests(unittest.TestCase):
    def test_read_only_connected_enabled_outputs(self):
        outputs = [{"id": 1, "connected": True, "enabled": True},
                   {"id": 2, "connected": False},
                   {"id": 3, "connected": True, "enabled": False},
                   {"id": 4, "connected": True}]
        with patch.object(kde_displays.subprocess, "run") as run:
            run.return_value.stdout = json.dumps({"outputs": outputs})
            self.assertEqual(kde_displays.read_outputs(), [outputs[0], outputs[3]])
            self.assertEqual(run.call_args.args[0], ["kscreen-doctor", "--json"])

    def test_mode_command_is_a_single_validated_argument(self):
        self.assertEqual(kde_displays.mode_command(2, "14"),
                         ["kscreen-doctor", "output.2.mode.14"])
        for bad in ("2.enable", "-1", "", "a"):
            with self.assertRaises(ValueError):
                kde_displays.mode_command(1, bad)


if __name__ == "__main__":
    unittest.main()

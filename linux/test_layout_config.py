from pathlib import Path
import base64
import json
import os
import subprocess
import tempfile
import unittest
import layout_config
from capture_runtime import barriers_for_layout, layout_transitions, remote_entry, validate_remote_topology, return_boundary, local_return


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.local = [{"id": "l", "x": 0, "y": 0, "width": 100, "height": 100}]
        self.remote = [{"id": "w", "x": -100, "y": 10, "width": 100, "height": 50}]

    def test_save_load_and_remote_adjacency_barrier(self):
        layout = layout_config.default_layout(self.local, self.remote)
        layout[1]["y"] = 30
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "layout.json"
            layout_config.save(path, layout)
            restored = layout_config.load(path)
        self.assertEqual(restored, layout)
        self.assertEqual(barriers_for_layout([(100, 100, 0, 0)], restored, "right"),
                         [(1, 100, 30, 100, 79)])
        self.assertEqual(barriers_for_layout([(100, 100, 0, 0)], restored, "left"), [])

    def test_reject_overlap_and_changed_topology(self):
        layout = layout_config.default_layout(self.local, self.remote)
        layout[1]["x"] = 99
        with self.assertRaises(ValueError):
            layout_config.validate(layout)
        layout[1]["x"] = 100
        with self.assertRaises(ValueError):
            barriers_for_layout([(100, 101, 0, 0)], layout, "right")

    def test_entry_maps_along_shared_edge_with_native_offsets(self):
        layout = layout_config.default_layout(self.local, self.remote)
        layout[1]["y"] = 30
        transitions = layout_transitions([(100, 100, 0, 0)], layout, "right")
        self.assertEqual(remote_entry(transitions, layout, "right", 1, (102, 55)),
                         (0, round(25 * 65535 / 49)))
        self.assertEqual(remote_entry(transitions, layout, "right", 1, (105, -100)), (0, 0))
        self.assertEqual(return_boundary(transitions[0], "right"), (1, -100, 10, 59))
        self.assertEqual(local_return(transitions[0], "right", (-100, 35)), (98.0, 55.0))
        with self.assertRaises(ValueError):
            local_return(transitions[0], "right", (-99, 35))
        with self.assertRaises(ValueError):
            remote_entry(transitions, layout, "right", 5, (100, 50))
        with self.assertRaises(ValueError):
            remote_entry(transitions, layout, "right", 1, None)

    def test_remote_topology_is_rechecked_before_capture(self):
        layout = layout_config.default_layout(self.local, self.remote)
        validate_remote_topology(layout, self.remote)
        changed = [dict(self.remote[0], width=101)]
        with self.assertRaises(ValueError):
            validate_remote_topology(layout, changed)

    def test_drag_viewport_and_snapping(self):
        layout = layout_config.default_layout(self.local, self.remote)
        scale, ox, oy = layout_config.viewport(layout, 448, 248, padding=24)
        self.assertGreater(scale, 0)
        self.assertGreaterEqual(ox, 0)
        self.assertGreaterEqual(oy, 0)
        self.assertEqual(layout_config.snap_position(layout, 1, 95, 30, 10), (100, 30))
        self.assertEqual(layout_config.snap_position(layout, 1, 80, 30, 10), (80, 30))
        self.assertEqual(layout_config.snap_position(layout, 1, 95, 150, 10), (95, 150))

    @unittest.skipUnless(os.name == "nt" and (Path(__file__).resolve().parents[1] / "windows/bin/Tests.exe").exists(), "Build on Windows first")
    def test_windows_layout_format_is_accepted(self):
        exe = Path(__file__).resolve().parents[1] / "windows/bin/Tests.exe"
        data = base64.b64decode(subprocess.check_output([str(exe), "--layout-json"]).strip())
        doc = json.loads(data)
        self.assertEqual(doc["version"], 1)
        layout_config.validate(doc["displays"])
        self.assertEqual((doc["displays"][1]["x"], doc["displays"][1]["y"]), (100, 25))


    def test_load_or_default_creates_missing_file_and_reuses_existing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "nested" / "display-layout.json"
            created = layout_config.load_or_default(path, self.local, self.remote)
            self.assertTrue(path.is_file())
            self.assertEqual(created, layout_config.default_layout(self.local, self.remote))
            created[1]["y"] = 42
            layout_config.save(path, created)
            reused = layout_config.load_or_default(
                path,
                lambda: self.fail("should not recompute local when file exists"),
                lambda: self.fail("should not recompute remote when file exists"),
            )
            self.assertEqual(reused[1]["y"], 42)


if __name__ == "__main__":
    unittest.main()

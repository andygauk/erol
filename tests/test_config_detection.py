"""Config + screenshot-folder detection tests.

Run from the repo root:  python -m unittest discover -s tests -v
Stdlib only, matching the rest of Erol.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402  (importing must not start the server)


class DetectionTests(unittest.TestCase):
    def test_returns_absolute_unique_paths(self):
        dirs = server.detect_screenshot_dirs()
        self.assertTrue(dirs, "detection should always propose at least one folder")
        for d in dirs:
            self.assertTrue(os.path.isabs(d), d)
        self.assertEqual(len(dirs), len(set(dirs)), "candidates must be de-duplicated")

    @unittest.skipUnless(os.name == "nt", "Windows-specific expectation")
    def test_windows_candidates_are_screenshot_folders(self):
        # Never hand back a whole Pictures library — only Screenshots* folders.
        for d in server.detect_screenshot_dirs():
            self.assertTrue(os.path.basename(d).lower().startswith("screenshots"), d)

    def test_stats_count_images_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(server._dir_stats(tmp), (0, 0.0))
            older = os.path.join(tmp, "a.png")
            newer = os.path.join(tmp, "b.png")
            for p in (older, newer):
                with open(p, "wb") as f:
                    f.write(b"x")
            os.utime(older, (1000, 1000))
            os.utime(newer, (2000, 2000))
            open(os.path.join(tmp, "notes.txt"), "w").close()
            count, newest = server._dir_stats(tmp)
            self.assertEqual(count, 2)          # .txt is not an image
            self.assertEqual(int(newest), 2000)
            self.assertEqual(server._dir_stats(os.path.join(tmp, "nope")), (0, 0.0))

    def test_expand_handles_vars_and_tilde(self):
        self.assertEqual(server._expand("~"), os.path.expanduser("~"))
        self.assertTrue(os.path.isabs(server._expand("relative/dir")))


class ConfigOverrideTests(unittest.TestCase):
    def setUp(self):
        self._orig = server.CONFIG_PATH
        self._tmp = tempfile.TemporaryDirectory()
        server.CONFIG_PATH = os.path.join(self._tmp.name, "config.json")

    def tearDown(self):
        server.CONFIG_PATH = self._orig
        self._tmp.cleanup()

    def _write(self, payload):
        with open(server.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f)

    def test_single_path_override_wins(self):
        with tempfile.TemporaryDirectory() as shots:
            self._write({"screenshots_dir": shots})
            dirs, source = server._resolve_watch_dirs()
            self.assertEqual(source, "config.json")
            self.assertEqual(dirs, [os.path.abspath(shots)])

    def test_list_override_keeps_order(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            self._write({"screenshots_dir": [a, b]})
            dirs, source = server._resolve_watch_dirs()
            self.assertEqual(source, "config.json")
            self.assertEqual(dirs, [os.path.abspath(a), os.path.abspath(b)])

    def test_blank_override_falls_back_to_detection(self):
        self._write({"screenshots_dir": "   "})
        dirs, source = server._resolve_watch_dirs()
        self.assertEqual(source, "auto-detected")
        self.assertTrue(dirs)

    def test_broken_json_falls_back_to_detection(self):
        with open(server.CONFIG_PATH, "w", encoding="utf-8") as f:
            f.write("{not json")
        dirs, source = server._resolve_watch_dirs()
        self.assertEqual(source, "auto-detected")
        self.assertTrue(dirs)

    def test_detection_prefers_folders_that_have_images(self):
        # A folder holding screenshots must outrank an empty one, newest first.
        with tempfile.TemporaryDirectory() as old, \
                tempfile.TemporaryDirectory() as new, \
                tempfile.TemporaryDirectory() as empty_dir:
            with open(os.path.join(old, "old.png"), "wb") as f:
                f.write(b"x")
            with open(os.path.join(new, "new.png"), "wb") as f:
                f.write(b"x")
            os.utime(os.path.join(old, "old.png"), (1000, 1000))
            os.utime(os.path.join(new, "new.png"), (2000, 2000))
            dirs, source = server._resolve_watch_dirs([empty_dir, old, new])
            self.assertEqual(source, "auto-detected")
            self.assertEqual(dirs[:2], [new, old])          # newest activity first
            self.assertEqual(dirs[2], empty_dir)            # empty folder last


if __name__ == "__main__":
    unittest.main()

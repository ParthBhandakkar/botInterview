"""HWND walk and capture-exclusion constants (no live Zoom window)."""

import unittest
from unittest.mock import patch

from stealth_overlay import WDA_EXCLUDEFROMCAPTURE, WS_EX_NOACTIVATE, apply_round_corners, toplevel_hwnd


class StealthHwndTests(unittest.TestCase):
    def test_exclude_from_capture_constant(self):
        self.assertEqual(WDA_EXCLUDEFROMCAPTURE, 0x11)
        self.assertEqual(WS_EX_NOACTIVATE, 0x08000000)

    def test_walks_child_hwnd_to_toplevel(self):
        chain = {10: 20, 20: 30, 30: 0}

        def get_parent(hwnd):
            return chain.get(int(hwnd), 0)

        with patch("stealth_overlay.user32.GetParent", side_effect=get_parent):
            self.assertEqual(toplevel_hwnd(10), 30)

    def test_inner_hwnd_is_toplevel_when_no_parent(self):
        with patch("stealth_overlay.user32.GetParent", return_value=0):
            self.assertEqual(toplevel_hwnd(42), 42)

    def test_round_corners_creates_region(self):
        with patch("stealth_overlay.user32.GetParent", return_value=0):
            with patch("stealth_overlay.gdi32.CreateRoundRectRgn", return_value=99) as create:
                with patch("stealth_overlay.user32.SetWindowRgn", return_value=1) as set_rgn:
                    ok = apply_round_corners(42, 800, 96, 16)
        self.assertTrue(ok)
        create.assert_called_once()
        set_rgn.assert_called_once_with(42, 99, True)


if __name__ == "__main__":
    unittest.main()

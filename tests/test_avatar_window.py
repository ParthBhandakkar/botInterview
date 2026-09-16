"""Avatar window waits to loop sitting.avi until voice and MuseTalk are live."""

import unittest
from unittest.mock import MagicMock, patch

from avatar_interviewer import AvatarInterviewer
from avatar_window import loading_canvas_active


class LoadingCanvasTests(unittest.TestCase):
    def test_sitting_clip_is_held_until_live(self):
        self.assertTrue(loading_canvas_active(False))
        self.assertFalse(loading_canvas_active(True))


class AvatarCloseTests(unittest.TestCase):
    def test_close_window_does_not_quit_overlay(self):
        quit_called = []
        window = MagicMock()
        window.is_visible = True
        with patch("avatar_interviewer.AvatarWindow", return_value=window):
            with patch("avatar_interviewer.TTSEngine"):
                with patch("avatar_interviewer.LLMEngine"):
                    avatar = AvatarInterviewer(parent=None, on_quit=lambda: quit_called.append(True))
                    avatar.close_window()
        self.assertEqual(quit_called, [])
        window.hide.assert_called()


if __name__ == "__main__":
    unittest.main()

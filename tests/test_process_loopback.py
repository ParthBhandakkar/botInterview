"""Unit tests for process-loopback helpers (no WASAPI activation)."""

import ctypes
import unittest

from process_loopback import (
    AUDIOCLIENT_ACTIVATION_PARAMS,
    PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE,
    PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE,
    bind_activate,
)


class ActivationParamsTests(unittest.TestCase):
    def test_exclude_mode_is_windows_include_inverse(self):
        self.assertEqual(PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE, 0)
        self.assertEqual(PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE, 1)

    def test_activation_params_are_at_least_twelve_bytes(self):
        self.assertGreaterEqual(ctypes.sizeof(AUDIOCLIENT_ACTIVATION_PARAMS), 12)

    def test_bind_activate_uses_qualified_wchar_path(self):
        class _Mmdevapi:
            def __init__(self):
                self.ActivateAudioInterfaceAsync = type("Fn", (), {})()

        bound = bind_activate(_Mmdevapi())
        self.assertIs(bound.argtypes[0], ctypes.c_wchar_p)

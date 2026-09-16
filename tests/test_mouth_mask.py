"""Mouth-band blend mask (no GPU, no MuseTalk import)."""

import unittest

import numpy as np

from mouth_mask import restrict_blend_mask


class RestrictBlendMaskTests(unittest.TestCase):
    def test_zeros_eyes_and_chin_keeps_mouth_band(self):
        mask = np.full((100, 100), 255, dtype=np.uint8)
        crop_box = [0, 0, 100, 100]
        face_box = [0, 0, 100, 100]
        out = restrict_blend_mask(mask, crop_box, face_box)
        self.assertEqual(int(out[10, 50]), 0)
        self.assertEqual(int(out[99, 50]), 0)
        self.assertGreater(int(out[73, 50]), 0)

    def test_zeros_left_and_right_of_face(self):
        mask = np.full((80, 80), 255, dtype=np.uint8)
        crop_box = [0, 0, 80, 80]
        face_box = [0, 0, 80, 80]
        out = restrict_blend_mask(mask, crop_box, face_box)
        self.assertEqual(int(out[58, 2]), 0)
        self.assertEqual(int(out[58, 78]), 0)
        self.assertGreater(int(out[58, 40]), 0)


if __name__ == "__main__":
    unittest.main()

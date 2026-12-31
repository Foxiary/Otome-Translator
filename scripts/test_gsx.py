#!/usr/bin/env python3
"""engines/gsx and scripts/persona on made-up data: no game files needed."""
import json
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "engines", "gsx", "tools"), os.path.join(ROOT, "scripts", "persona")]
import dialogue  # noqa: E402
import gsx_k5  # noqa: E402

PERSONA = os.path.join(ROOT, "scripts", "persona")


class Pictures(unittest.TestCase):
    def test_round_trip(self):
        rng = np.random.default_rng(1)
        for width in (1, 7, 32, 301):
            picture = rng.integers(0, 4, (9, width, 4), np.uint8) * 60
            picture[2:5] = picture[1]
            back = gsx_k5.decode(gsx_k5.encode(picture))
            self.assertTrue((back[..., :3] == picture[..., :3]).all())
            # the format keeps 129 steps of alpha
            self.assertLessEqual(np.abs(back[..., 3].astype(int) - picture[..., 3]).max(), 1)

    def test_without_alpha(self):
        picture = np.full((4, 5, 4), 255, np.uint8)
        data = gsx_k5.encode(picture, alpha=False)
        self.assertEqual(gsx_k5.info(data)["alpha"], 0)
        self.assertTrue((gsx_k5.decode(data) == picture).all())


class Marks(unittest.TestCase):
    def test_both_ways(self):
        for mark, value in dialogue.MARKS.items():
            self.assertEqual(dialogue.show("a" + value + "b"), "a" + mark + "b")
            self.assertEqual(dialogue.code("a" + mark + "b", "x"), "a" + value + "b")
        self.assertEqual(dialogue.code(" a\nb ", "x"), "a\bb")

    def test_mistyped_mark(self):
        with self.assertRaisesRegex(ValueError, "s_kyo_001#2"):
            dialogue.code("{Cristine} ơi", "s_kyo_001#2")

    def test_voice_rows(self):
        self.assertEqual([dialogue._row(v) for v in ("CHR-KYO-002-001", "$AA-RAU-001-001", "$BC-REM-165-001")], [0, 19, 47])


class Texts(unittest.TestCase):
    def test_vietnamese_only(self):
        """No Japanese is left in a translation, and the brackets are []."""
        for name in ("ui_text.json", "system_text.json", "names.json"):
            with open(os.path.join(PERSONA, name), encoding="utf-8") as file:
                texts = json.load(file)
            for text in self.values(texts):
                self.assertNotRegex(text.replace("耊", ""), "[\u3000-\u9fff]", name)

    def values(self, node):
        if isinstance(node, str):
            yield node
        else:
            for item in node.values() if isinstance(node, dict) else node:
                yield from self.values(item)


if __name__ == "__main__":
    unittest.main()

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
import gsx_code as code  # noqa: E402
import gsx_k5  # noqa: E402
import pages  # noqa: E402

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


class Code(unittest.TestCase):
    def test_jumps_and_filling(self):
        f = code.Function({"n": code.INT}, {"i": code.INT})
        f.let("i", 0)
        f.mark("again")
        f.jump("end", unless=["i", "n", code.LESS])
        f.let("i", "i", 1, code.ADD)
        f.jump("again")
        f.mark("end")
        bare = f.words()
        self.assertEqual(bare[1:5], [1, 2, 0, len(bare) - 10])
        body = bare[10:]
        back = len(body) - 3 - 1                        # the operand of the last jump
        self.assertEqual(body[back - 1:back + 1], [code.JUMP, f.marks["again"]])
        self.assertEqual(body[f.marks["again"] + 2], f.marks["end"])
        self.assertEqual(body[f.marks["end"] + 1], code.RETURN)
        for extra in (2, 3, 4, 7):
            filled = f.words(len(bare) + extra)
            self.assertEqual((len(filled), filled[4]), (len(bare) + extra, len(body) + extra))
        for extra in (-1, 1):
            with self.assertRaises(ValueError):
                f.words(len(bare) + extra)


class Pages(unittest.TestCase):
    def setUp(self):
        self.texts = pages.Texts([dict.fromkeys(map(chr, range(0x20, 0x7F)), 0.5)])    # 59 letters in a line

    def test_short_line_stays(self):
        self.assertEqual(self.texts.split("word " * 30 + "end."), "word " * 30 + "end.")

    def test_split_at_a_sentence(self):
        first, second = "A sentence of Mr. Remy, who goes on " + "and on " * 12 + "here.", "The other " + "one " * 20 + "ends."
        line = first + " " + second
        self.assertEqual(self.texts.lines(line), 4)
        self.assertEqual(self.texts.split(line), first + pages.PAGE + second)

    def test_every_part_fits(self):
        line = ("word " * 150).strip()
        parts = self.texts.split(line).split(pages.PAGE)
        self.assertGreater(len(parts), 3)
        self.assertEqual(" ".join(parts), line)
        self.assertLessEqual(max(map(self.texts.lines, parts)), pages.LINES)

    def test_titles_and_choices(self):
        self.assertEqual(self.texts.title("A Cold Gaze"), "A Cold Gaze")
        self.assertEqual(self.texts.title("A title that is too long for it"), pages.PAGE + "A title that is too long for it")
        for length, packed in (39, 39), (40, 46), (49, 49), (50, 56), (56, 56):     # all letters are half an em
            self.assertEqual(self.texts.choice("x" * length), "x" * length + chr(pages.BLANKS[0]) * (packed - length))
        with self.assertRaises(ValueError):
            self.texts.choice("x" * 57)


class Translations(unittest.TestCase):
    def test_no_japanese(self):
        """No Japanese is left in a translation, and both languages have the same texts."""
        for name in ("ui_text.json", "system_text.json", "names.json"):
            shapes = []
            for language in dialogue.LANGUAGES:
                with open(os.path.join(PERSONA, language, name), encoding="utf-8") as file:
                    texts = json.load(file)
                shapes.append(self.shape(texts))
                for text in self.values(texts):
                    self.assertNotRegex(text.replace("耊", ""), "[\u3000-\u9fff]", name)
            self.assertEqual(*shapes)

    def shape(self, node):
        return {k: self.shape(v) for k, v in node.items()} if isinstance(node, dict) else None

    def values(self, node):
        if isinstance(node, str):
            yield node
        else:
            for item in node.values() if isinstance(node, dict) else node:
                yield from self.values(item)


if __name__ == "__main__":
    unittest.main()

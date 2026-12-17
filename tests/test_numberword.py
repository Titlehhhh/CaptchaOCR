import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "webapp"))

import numberword  # noqa: E402


class NumberWordTests(unittest.TestCase):
    def test_self_test(self):
        self.assertEqual(numberword.self_test(), [])

    def test_canonical_examples(self):
        self.assertEqual(numberword.spell(365), "триста шестьдесят пять")
        self.assertEqual(numberword.parse("триста шестьдесят пять"), 365)
        self.assertEqual(numberword.parse("  Триста-шестьдесят пять! "), 365)
        self.assertEqual(numberword.solve("пятьсот семьдесят шесть"), "576")

    def test_phrases_and_captions(self):
        # Caption text may survive OCR alongside the number words.
        caption = "ВВЕДИТЕ ТОЛЬКО ЦИФРЫ"
        self.assertEqual(numberword.parse(caption + " сто девяносто пять",
                                         ignore_unknown=True), 195)
        self.assertEqual(numberword.solve("ВВЕДИТЕ ЦИФРЫ С КАРТИНКИ В ЧАТ "
                                          "девятьсот сорок два",
                                          ignore_unknown=True), "942")
        with self.assertRaises(ValueError):
            numberword.parse(caption + " сто девяносто пять")

    def test_unknown_and_empty(self):
        self.assertIsNone(numberword.solve(""))
        self.assertIsNone(numberword.solve("abc"))
        with self.assertRaises(ValueError):
            numberword.parse("сто невалидное")
        with self.assertRaises(ValueError):
            numberword.spell(1000)
        with self.assertRaises(ValueError):
            numberword.spell(-1)

    def test_type_detection(self):
        for tid in ("out_ru/GalleryCaptcha/ru-numberword",
                    "out_ru/GalleryCaptcha/ru-numberword-caption",
                    "out_ru/LimboFilter/map",
                    "LimboFilter/map"):
            self.assertTrue(numberword.is_numberword_type(tid), tid)
        for tid in (None, "", "out/InstantlyMoist/Captcha/textcaptcha",
                    "out_ru/LimboFilter/digits"):
            self.assertFalse(numberword.is_numberword_type(tid), tid)

    def test_dataset_labels(self):
        total = 0
        good = 0
        missing = 0
        dataset = os.path.join(ROOT, "dataset")
        for rel in ("out_ru/GalleryCaptcha/ru-numberword",
                    "out_ru/GalleryCaptcha/ru-numberword-caption",
                    "out_ru/LimboFilter/map"):
            path = os.path.join(dataset, rel.replace("/", os.sep), "labels.jsonl")
            if not os.path.isfile(path):
                missing += 1
                continue
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    row = json.loads(line)
                    total += 1
                    if numberword.solve(row.get("text"), ignore_unknown=False) == str(row.get("answer")):
                        good += 1
        if missing:
            self.skipTest("local labels for some word-to-number types are missing")
        self.assertGreater(total, 0)
        self.assertEqual(good, total)


if __name__ == "__main__":
    unittest.main()

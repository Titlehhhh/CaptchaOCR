import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from webapp import type_policy  # noqa: E402


class TypePolicyTests(unittest.TestCase):
    def test_policy_shape(self):
        self.assertEqual(len(type_policy.TYPE_POLICY), 27)
        for tid, policy in type_policy.TYPE_POLICY.items():
            self.assertTrue(policy["charset"], tid)
            self.assertLessEqual(policy["min_len"], policy["max_len"], tid)

    def test_lookup_and_unknown(self):
        p = type_policy.lookup_type_policy("out_ru/LimboFilter/digits")
        self.assertEqual(p["charset"], "0123456789")
        self.assertEqual(type_policy.lookup_type_policy("LimboFilter/digits"), p)
        self.assertEqual(type_policy.lookup_type_policy("out/Archy-X/Krypton/map")
                         ["max_len"], 5)
        self.assertIsNone(type_policy.lookup_type_policy(None))
        self.assertIsNone(type_policy.lookup_type_policy(""))
        self.assertIsNone(type_policy.lookup_type_policy("out/Unknown/type"))
        self.assertIsNone(type_policy.allowed_chars("out/Unknown/type"))

    def test_allowed_indices(self):
        class Vocab:
            table = {ch: i for i, ch in enumerate("0123456789abcdef")}

        idx = type_policy.allowed_indices("out_ru/LimboFilter/digits", Vocab)
        self.assertEqual(idx, list(range(10)))
        self.assertIsNone(type_policy.allowed_indices("out/Unknown/type", Vocab))

    def test_numberword_policy_and_solver_hook(self):
        for tid in ("out_ru/GalleryCaptcha/ru-numberword",
                    "out_ru/GalleryCaptcha/ru-numberword-caption",
                    "out_ru/LimboFilter/map"):
            p = type_policy.lookup_type_policy(tid)
            self.assertEqual(p["solver"], "ru-numberword")
            self.assertEqual(type_policy.solve_answer("сто двадцать три", tid), "123")
        self.assertIsNone(type_policy.solve_answer("123", "out_ru/LimboFilter/digits"))

    def test_policy_matches_local_labels_when_present(self):
        dataset = os.path.join(ROOT, "dataset")
        roots = [os.path.join(dataset, "out"), os.path.join(dataset, "out_ru")]
        present = [r for r in roots if os.path.isdir(r)]
        if not present:
            self.skipTest("local labels are not present")
        derived = {}
        for root in present:
            derived.update(type_policy.derive_policy_from_labels(root))
        missing = sorted(set(type_policy.TYPE_POLICY) - set(derived))
        if missing:
            self.skipTest("local labels incomplete: %s" % ", ".join(missing[:3]))
        for tid, expected in type_policy.TYPE_POLICY.items():
            got = derived[tid]
            self.assertEqual(got["charset"], expected["charset"], tid)
            self.assertEqual(got["min_len"], expected["min_len"], tid)
            self.assertEqual(got["max_len"], expected["max_len"], tid)


if __name__ == "__main__":
    unittest.main()

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    import torch
    from train.finetune.ppocr_core import (_apply_view, ctc_prefix_beam_search,
                                           greedy_decode)
except ImportError:  # stdlib-only environment: policy/solver tests still run
    torch = None


class FakeVocab:
    character_list = ["blank", "a", "b", "c"]
    blank = 0
    table = {"a": 1, "b": 2, "c": 3}

    def __len__(self):
        return len(self.character_list)

    def decode(self, indices):
        return "".join(self.character_list[int(i)] for i in indices)


@unittest.skipIf(torch is None, "torch is not available")
class DecodeCoreTests(unittest.TestCase):
    def test_greedy_allowed_mask(self):
        vocab = FakeVocab()
        # Strongest class is c (not allowed); mask must force a or b.
        logp = torch.tensor([[[-10.0, -1.0, -2.0, 0.0]]])
        self.assertEqual(greedy_decode(logp, vocab)[0], "c")
        self.assertEqual(greedy_decode(logp, vocab, allowed=[1, 2])[0], "a")

    def test_beam_allowed_and_length_constraints(self):
        vocab = FakeVocab()
        logp = torch.full((2, 4), -10.0)
        logp[0, 1] = 0.0   # a at t0
        logp[1, 2] = 0.0   # b at t1
        self.assertEqual(ctc_prefix_beam_search(logp, vocab, beam_width=5), "ab")
        self.assertEqual(ctc_prefix_beam_search(logp, vocab, beam_width=5,
                                                allowed=[1, 2]), "ab")
        self.assertEqual(ctc_prefix_beam_search(logp, vocab, beam_width=5,
                                                allowed=[1]), "a")
        self.assertEqual(ctc_prefix_beam_search(logp, vocab, beam_width=5,
                                                max_len=1), "a")
        self.assertEqual(ctc_prefix_beam_search(logp, vocab, beam_width=5,
                                                min_len=2), "ab")
        # Impossible length falls back to the best beam instead of empty output.
        self.assertEqual(ctc_prefix_beam_search(logp, vocab, beam_width=5,
                                                min_len=3, max_len=3), "ab")

    def test_apply_view(self):
        px = torch.arange(2 * 3 * 4 * 6, dtype=torch.float32).reshape(2, 3, 4, 6)
        self.assertTrue(torch.equal(_apply_view(px, "id"), px))
        shifted = _apply_view(px, "shift2")
        self.assertEqual(tuple(shifted.shape), tuple(px.shape))
        self.assertTrue(torch.equal(shifted[..., 2:], px[..., :-2]))
        self.assertEqual(float(shifted[..., :2].abs().sum()), 0.0)
        vshift = _apply_view(px, "vshift-1")
        self.assertTrue(torch.equal(vshift[..., :-1, :], px[..., 1:, :]))
        self.assertTrue(torch.equal(_apply_view(px, "contrast1.1"), px * 1.1))
        with self.assertRaises(ValueError):
            _apply_view(px, "bogus")


if __name__ == "__main__":
    unittest.main()

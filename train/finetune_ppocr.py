import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from train.finetune_common import (DEFAULT_VAL_TYPES, GROUP_C, norm)  # noqa: E402
from train.ppocr_core import (DEFAULT_MODEL, aggregate, build_split,  # noqa: E402
                              evaluate, forward_logits, greedy_decode, print_per_type)
from train.ppocr_run import main  # noqa: E402
from train.ppocr_data import (PPOCRDataset, Vocab, build_eval_items,  # noqa: E402
                              build_items, collate, find_types, read_labels)


if __name__ == "__main__":
    sys.exit(main())

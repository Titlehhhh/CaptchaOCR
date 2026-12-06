import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.check_bands import build_parser, mode_ink  # noqa: E402

USAGE = "check the bands of a dataset against the labels (the ink rule of check_bands.py)"


def main(argv=None):
    source = sys.argv[1:] if argv is None else argv
    argv = list(source)
    if not argv or "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    verbose = "--verbose" in argv
    roots = [a for a in argv if not a.startswith("--")]
    if not roots:
        print(USAGE)
        return 2
    return mode_ink(roots, verbose)


if __name__ == "__main__":
    sys.exit(main())

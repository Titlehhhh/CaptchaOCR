import os

REPO = os.path.dirname(os.path.abspath(__file__))

DATASET = os.path.join(REPO, "dataset")
OUT = os.path.join(DATASET, "out")
OUT_RU = os.path.join(DATASET, "out_ru")
REPORTS = os.path.join(REPO, "reports")


def results(name):
    return os.path.join(REPORTS, name)

import os

from paths import REPO

os.environ.setdefault("HF_HOME", os.path.join(REPO, "build", "hf_cache"))

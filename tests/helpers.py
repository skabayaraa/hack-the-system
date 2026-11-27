import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("ILT_PSEUDONYM_KEY", "test-key")

import loader  # noqa: E402


def normalized_dir():
    """data/raw-ийг түр хавтсанд хэвшүүлж буцаана."""
    d = tempfile.mkdtemp(prefix="ilt-norm-")
    tables, report = loader.load_raw(os.path.join(ROOT, "data", "raw"))
    loader.write_normalized(tables, report, d)
    return d

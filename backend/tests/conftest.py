import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def sample_case(tmp_path_factory):
    import make_sample_case
    d = tmp_path_factory.mktemp("case")
    make_sample_case.main(str(d))
    return d

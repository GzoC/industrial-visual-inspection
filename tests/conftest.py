import subprocess
import sys
import pytest


@pytest.fixture(scope="session")
def demo(tmp_path_factory):
    root = tmp_path_factory.mktemp("ensayo") / "demo"
    subprocess.run([sys.executable, "-m", "inspection.cli", "demo", "--out", str(root)], check=True)
    return root

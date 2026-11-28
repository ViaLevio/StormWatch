import subprocess
import sys
from pathlib import Path


def test_committed_contracts_and_examples() -> None:
    root = Path(__file__).resolve().parents[3]
    subprocess.run([sys.executable, str(root / "scripts" / "validate_contracts.py")], check=True)

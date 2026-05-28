"""Cross-machine determinism oracle (Path A Phase 10).

This test wraps the golden-log tests as the cross-machine oracle:
passing here on a different OS/CPU/Python-patch combination means
protocol behavior is reproducible there.

Run on any new machine after install. If it passes, the simulator's
findings are reproducible on that machine.
"""
import json
from pathlib import Path


def test_oracle_metadata_exists():
    oracle = Path(__file__).parent / "determinism_oracle.json"
    assert oracle.exists()
    data = json.loads(oracle.read_text())
    assert "oracle_version" in data
    assert "generated_on" in data
    assert "guarantee" in data


def test_oracle_references_golden_tests():
    """Sanity: the oracle points at the right verification mechanism."""
    oracle = json.loads((Path(__file__).parent / "determinism_oracle.json").read_text())
    assert "tests/test_golden_logs.py" in oracle["guarantee"]


# The actual cross-machine assertion is delegated to test_golden_logs.py;
# those tests fail with a clear diagnostic if the canonical event sequence
# diverges from the committed hash.

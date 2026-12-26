"""Check that every number recorded for the coach report matches its source file."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from config import OUTPUT_DIR  # noqa: E402

NUMBERS = OUTPUT_DIR / "stage5" / "report_numbers.csv"


@pytest.mark.skipif(not NUMBERS.exists(), reason="Build the report first")
def test_report_numbers_match_their_source():
    numbers = pd.read_csv(NUMBERS)
    assert len(numbers) > 30
    for n in numbers.itertuples():
        table = pd.read_csv(OUTPUT_DIR / n.file)
        assert (table[n.column] - n.value).abs().min() < 1e-9, n

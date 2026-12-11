from __future__ import annotations

import subprocess
import sys
from pathlib import Path
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "init_sample_data.py"
SAMPLE_TASKS = ROOT / "data" / "sample_tasks.csv"
SAMPLE_PROJECTS = ROOT / "data" / "sample_projects.csv"


def test_sample_data_initializer_copies_public_samples_to_runtime_directory(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--target-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    initialized_tasks = pd.read_csv(tmp_path / "tasks.csv", keep_default_na=False)
    sample_tasks = pd.read_csv(SAMPLE_TASKS, keep_default_na=False)

    assert initialized_tasks["due_date"].ne("").all()
    assert pd.to_datetime(initialized_tasks["due_date"], format="%Y-%m-%d", errors="raise").notna().all()
    assert initialized_tasks.drop(columns=["due_date"]).equals(sample_tasks.drop(columns=["due_date"]))
    assert (tmp_path / "projects.csv").read_text(encoding="utf-8") == SAMPLE_PROJECTS.read_text(encoding="utf-8")

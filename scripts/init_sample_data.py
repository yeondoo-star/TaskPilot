#!/usr/bin/env python3
"""Initialize ignored runtime CSV files from tracked public sample data."""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_FILES = {
    "sample_tasks.csv": "tasks.csv",
    "sample_projects.csv": "projects.csv",
}


def initialize_sample_data(target_dir: Path, *, force: bool = False) -> list[Path]:
    """Copy tracked samples into the runtime directory without overwriting by default."""
    target_dir.mkdir(parents=True, exist_ok=True)
    destinations = [target_dir / destination for destination in SAMPLE_FILES.values()]
    existing = [path for path in destinations if path.exists()]
    if existing and not force:
        names = ", ".join(path.name for path in existing)
        raise FileExistsError(f"기존 런타임 데이터가 있어 초기화를 중단했습니다: {names}")

    copied: list[Path] = []
    for source_name, destination_name in SAMPLE_FILES.items():
        source = ROOT / "data" / source_name
        destination = target_dir / destination_name
        shutil.copyfile(source, destination)
        copied.append(destination)
    return copied


def main() -> int:
    parser = argparse.ArgumentParser(description="공개용 합성 샘플 데이터로 런타임 CSV를 초기화합니다.")
    parser.add_argument("--target-dir", type=Path, default=ROOT / "data", help="런타임 CSV를 생성할 폴더")
    parser.add_argument("--force", action="store_true", help="기존 런타임 CSV를 덮어씁니다.")
    args = parser.parse_args()

    try:
        copied = initialize_sample_data(args.target_dir, force=args.force)
    except FileExistsError as error:
        print(error)
        print("기존 데이터를 유지하려면 아무 작업도 하지 마세요. 합성 데이터로 재설정하려면 --force를 사용하세요.")
        return 1

    print("합성 샘플 데이터를 초기화했습니다:")
    for path in copied:
        print(f"- {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

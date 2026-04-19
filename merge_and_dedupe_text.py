"""Merge multiple text files and drop duplicate lines (order preserved)."""
import argparse
from pathlib import Path


def merge_and_dedupe(file_paths: list[Path], output_file: Path) -> None:
    seen: dict[str, None] = {}
    for file_path in file_paths:
        with file_path.open(encoding="utf-8") as f:
            for line in f:
                seen.setdefault(line, None)

    with output_file.open("w", encoding="utf-8") as f:
        f.writelines(seen)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="Text files to merge")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("merged_deduped.txt"),
        help="Output path (default: merged_deduped.txt)",
    )
    args = parser.parse_args()
    merge_and_dedupe(args.inputs, args.output)


if __name__ == "__main__":
    main()

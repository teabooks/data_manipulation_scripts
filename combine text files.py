"""Combine all .txt files in a directory and drop duplicate lines (order preserved)."""
import argparse
from pathlib import Path


def combine_and_dedupe(directory: Path, output: Path) -> None:
    seen: dict[str, None] = {}
    for path in sorted(directory.glob("*.txt")):
        if path.resolve() == output.resolve():
            continue
        with path.open(encoding="utf-8") as f:
            for line in f:
                seen.setdefault(line, None)

    with output.open("w", encoding="utf-8") as f:
        f.writelines(seen)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing .txt files")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("deduped_lines.txt"),
        help="Path for the combined output (default: deduped_lines.txt)",
    )
    args = parser.parse_args()
    combine_and_dedupe(args.directory, args.output)


if __name__ == "__main__":
    main()

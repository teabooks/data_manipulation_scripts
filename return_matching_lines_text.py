"""Print lines from a text file that match any of the given regex patterns."""
import argparse
import re
from pathlib import Path


def find_matches(patterns: list[str], filepath: Path) -> list[str]:
    compiled = [re.compile(p) for p in patterns]
    matches: list[str] = []
    with filepath.open(encoding="utf-8") as f:
        for line in f:
            if any(p.search(line) for p in compiled):
                matches.append(line.rstrip("\n"))
    return matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filepath", type=Path, help="Path to the text file to search")
    parser.add_argument("patterns", nargs="+", help="One or more regex patterns")
    args = parser.parse_args()

    matches = find_matches(args.patterns, args.filepath)
    if matches:
        for match in matches:
            print(match)
    else:
        print("None of the patterns were found in the text file.")


if __name__ == "__main__":
    main()

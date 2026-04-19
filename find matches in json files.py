"""Find sentences containing a key phrase across JSON files in a directory."""
import argparse
import json
from pathlib import Path
from typing import Iterator


def iter_strings(node: object) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from iter_strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from iter_strings(item)


def find_sentences(directory: Path, key_phrase: str) -> list[str]:
    matches: list[str] = []
    for path in sorted(directory.glob("*.json")):
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        for text in iter_strings(data):
            for sentence in text.splitlines():
                if key_phrase in sentence:
                    matches.append(sentence)
    return matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing .json files")
    parser.add_argument("key_phrase", help="Substring to search for")
    args = parser.parse_args()

    for sentence in find_sentences(args.directory, args.key_phrase):
        print(sentence)


if __name__ == "__main__":
    main()

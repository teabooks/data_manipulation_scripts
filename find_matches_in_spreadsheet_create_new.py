"""Filter rows of an Excel file where a column contains a given substring."""
import argparse
from pathlib import Path

import pandas as pd


def filter_rows(filepath: Path, column: str, value: str, output: Path) -> int:
    df = pd.read_excel(filepath)
    if column not in df.columns:
        raise ValueError(f"Column {column!r} not found in {filepath}")

    mask = df[column].astype(str).str.contains(value, case=False, na=False, regex=False)
    df[mask].to_excel(output, index=False)
    return int(mask.sum())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filepath", type=Path, help="Path to the source Excel file")
    parser.add_argument("column", help="Column name to search")
    parser.add_argument("value", help="Substring to match (case-insensitive)")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("filtered_spreadsheet.xlsx"),
        help="Output path (default: filtered_spreadsheet.xlsx)",
    )
    args = parser.parse_args()

    count = filter_rows(args.filepath, args.column, args.value, args.output)
    print(f"Wrote {count} matching row(s) to {args.output}")


if __name__ == "__main__":
    main()

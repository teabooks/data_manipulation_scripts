"""Report rows in an Excel file that duplicate other rows on a given subset of columns."""
import argparse
from pathlib import Path

import pandas as pd


def find_duplicates(filepath: Path, columns: list[str]) -> pd.DataFrame:
    df = pd.read_excel(filepath)
    missing = set(columns) - set(df.columns)
    if missing:
        raise ValueError(f"Columns not found in spreadsheet: {sorted(missing)}")
    return df[df.duplicated(subset=columns, keep=False)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filepath", type=Path, help="Path to the Excel file")
    parser.add_argument(
        "columns", nargs="+",
        help="One or more column names to check for duplicates",
    )
    args = parser.parse_args()

    duplicates = find_duplicates(args.filepath, args.columns)
    if duplicates.empty:
        print("No duplicates found.")
    else:
        print(duplicates.to_string(index=False))


if __name__ == "__main__":
    main()

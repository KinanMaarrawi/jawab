"""Download the Quran dataset CSV from GitHub and print a summary."""

from pathlib import Path

import pandas as pd
import requests

DATASET_URL = "https://raw.githubusercontent.com/malekverse/quran-dataset/main/quran_dataset.csv"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
OUTPUT_PATH = DATA_DIR / "quran_dataset.csv"


def download(url: str, dest: Path) -> None:
    """Stream the CSV at `url` to `dest`, creating parent directories as needed."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url}")
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in response.iter_content(chunk_size=1 << 16):
                fh.write(chunk)
    print(f"Saved to {dest} ({dest.stat().st_size / 1024:.1f} KiB)")


def summarize(path: Path) -> None:
    """Print row count, columns, null counts, and the first 3 rows."""
    df = pd.read_csv(path)
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_colwidth", 60)

    print(f"\nRows: {len(df)}")
    print(f"Columns ({len(df.columns)}): {list(df.columns)}")
    print("\nDtypes / null counts:")
    print(pd.DataFrame({"dtype": df.dtypes, "nulls": df.isna().sum()}))
    print("\nFirst 3 rows:")
    print(df.head(3).to_string())


def main() -> None:
    download(DATASET_URL, OUTPUT_PATH)
    summarize(OUTPUT_PATH)


if __name__ == "__main__":
    main()

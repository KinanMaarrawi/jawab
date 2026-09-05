"""Clean the raw Quran CSV: dedupe, patch known-bad translations, drop `_id`, validate, save."""

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAW_PATH = DATA_DIR / "quran_dataset.csv"
CLEAN_PATH = DATA_DIR / "quran_clean.csv"

EXPECTED_ROWS = 6236
EXPECTED_SURAHS = 114

# The upstream CSV truncates these two English translations. Full text is from
# Dr. Mustafa Khattab, *The Clear Quran* (the translation the dataset uses), via quran.com.
TRANSLATION_PATCHES: dict[tuple[int, int], str] = {
    (2, 217): (
        "They ask you ˹O Prophet˺ about fighting in the sacred months. Say, “Fighting during "
        "these months is a great sin. But hindering ˹others˺ from the Path of Allah, rejecting "
        "Him, and expelling the worshippers from the Sacred Mosque is ˹a˺ greater ˹sin˺ in the "
        "sight of Allah. For persecution is far worse than killing. And they will not stop "
        "fighting you until they turn you away from your faith—if they can. And whoever among "
        "you renounces their own faith and dies a disbeliever, their deeds will become void in "
        "this life and in the Hereafter. It is they who will be the residents of the Fire. They "
        "will be there forever.”"
    ),
    (55, 27): "Only your Lord Himself, full of Majesty and Honour, will remain ˹forever˺.",
}


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Return a deduplicated, patched, validated copy of the raw dataframe."""
    before = len(df)
    df = df.drop_duplicates(subset=["surah_no", "ayah_no_surah"]).copy()
    print(f"Dropped {before - len(df)} duplicate rows ({before} -> {len(df)})")

    df = df.drop(columns=["_id"], errors="ignore")

    for (surah, ayah), text in TRANSLATION_PATCHES.items():
        mask = (df["surah_no"] == surah) & (df["ayah_no_surah"] == ayah)
        assert mask.sum() == 1, f"expected exactly one row for {surah}:{ayah}"
        old = df.loc[mask, "ayah_en"].item()
        df.loc[mask, "ayah_en"] = text
        print(f"Patched {surah}:{ayah}: {old!r} -> {text[:60]!r}...")

    df = df.sort_values("ayah_no_quran").reset_index(drop=True)
    df["sajdah_no"] = df["sajdah_no"].astype("Int64")  # nullable int instead of float NaN
    return df


def validate(df: pd.DataFrame) -> None:
    """Fail loudly if the cleaned data does not look like the full Quran."""
    assert len(df) == EXPECTED_ROWS, f"expected {EXPECTED_ROWS} rows, got {len(df)}"
    assert df["surah_no"].nunique() == EXPECTED_SURAHS
    assert df["ayah_no_quran"].tolist() == list(range(1, EXPECTED_ROWS + 1)), "ayah_no_quran gap"
    assert not df.duplicated(["surah_no", "ayah_no_surah"]).any()
    for col in ("ayah_ar", "ayah_en"):
        assert df[col].str.strip().ne("").all(), f"empty values in {col}"
    # Any ayah with many Arabic words but a very short translation is probably truncated.
    suspicious = df[(df["ayah_en"].str.len() < 25) & (df["no_of_word_ayah"] > 5)]
    assert suspicious.empty, (
        f"suspiciously short translations:\n{suspicious[['surah_no', 'ayah_no_surah', 'ayah_en']]}"
    )
    print("Validation passed.")


def main() -> None:
    df = pd.read_csv(RAW_PATH)
    df = clean(df)
    validate(df)
    df.to_csv(CLEAN_PATH, index=False)
    print(f"Wrote {CLEAN_PATH} ({len(df)} rows, {len(df.columns)} columns)")


if __name__ == "__main__":
    main()

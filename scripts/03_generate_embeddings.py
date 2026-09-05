"""Embed every ayah's English translation with multilingual-e5-large.

Writes `data/embeddings.npy` (float32, L2-normalised, in the order of `data/embedding_ids.json`).
That pair IS the index: 6,236 x 1,024 is 25 MB, so search is an exact matmul at request time and
there is no vector database to keep in sync. Metadata is read straight from the clean CSV.
"""

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CLEAN_PATH = DATA_DIR / "quran_clean.csv"
EMB_PATH = DATA_DIR / "embeddings.npy"
IDS_PATH = DATA_DIR / "embedding_ids.json"

MODEL_NAME = "intfloat/multilingual-e5-large"
BATCH_SIZE = 32


def ayah_id(row: pd.Series) -> str:
    return f"{row.surah_no}:{row.ayah_no_surah}"


def main() -> None:
    df = pd.read_csv(CLEAN_PATH)
    assert len(df) == 6236, f"expected clean data with 6236 rows, got {len(df)}"

    ids = [ayah_id(r) for r in df.itertuples()]
    passages = [f"passage: {text}" for text in df["ayah_en"]]

    print(f"Loading {MODEL_NAME} ...")
    model = SentenceTransformer(MODEL_NAME)
    print(f"Using device: {model.device}")  # 'cuda:0' also means ROCm on AMD

    print(f"Embedding {len(passages)} passages (batch={BATCH_SIZE}) ...")
    t0 = time.time()
    embeddings = model.encode(
        passages,
        batch_size=BATCH_SIZE,
        normalize_embeddings=True,
        show_progress_bar=True,
        convert_to_numpy=True,
    ).astype(np.float32)
    print(f"Done in {time.time() - t0:.0f}s; shape={embeddings.shape}")

    np.save(EMB_PATH, embeddings)
    IDS_PATH.write_text(json.dumps(ids))
    print(f"Wrote {EMB_PATH.name} ({embeddings.nbytes / 1e6:.0f} MB) and {IDS_PATH.name}")


if __name__ == "__main__":
    main()

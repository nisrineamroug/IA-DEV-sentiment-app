#!/usr/bin/env python
"""Prepare and split the demonstration dataset for the DVC pipeline."""
import argparse
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

RACINE = Path(__file__).resolve().parents[1]
SOURCE = RACINE / "data" / "demo_reviews.csv"
SORTIE = RACINE / "data" / "prepared"


def construire_split(
    source: Path = SOURCE,
    sortie: Path = SORTIE,
    test_size: float = 0.25,
    seed: int = 42,
) -> tuple[int, int]:
    if not source.exists():
        raise SystemExit("data/demo_reviews.csv absent : lancez python src/make_demo.py")
    df = pd.read_csv(source)
    train_df, test_df = train_test_split(
        df,
        test_size=test_size,
        random_state=seed,
        stratify=df["label"],
    )
    sortie.mkdir(parents=True, exist_ok=True)
    train_df.to_csv(sortie / "train.csv", index=False)
    test_df.to_csv(sortie / "test.csv", index=False)
    return len(train_df), len(test_df)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-size", type=float, default=0.25)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    n_train, n_test = construire_split(test_size=args.test_size, seed=args.seed)
    print(f"{n_train} avis d'entraînement, {n_test} avis de test -> data/prepared")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

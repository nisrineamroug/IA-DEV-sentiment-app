#!/usr/bin/env python
"""Entraîne et sauvegarde le modèle de sentiment.

Usage :
  python src/train.py              # jeu de démonstration (data/demo_reviews.csv)
  python src/train.py --allocine   # vrai jeu public : 20 000 avis Allociné

Produit : models/sentiment.joblib et models/metrics.json
"""
import argparse
import json
import os
from datetime import date
from pathlib import Path

import joblib
import mlflow
import mlflow.sklearn
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from ruamel.yaml import YAML

RACINE = Path(__file__).resolve().parents[1]
DEMO = RACINE / "data" / "demo_reviews.csv"
URL_ALLOCINE = (
    "https://huggingface.co/datasets/tblard/allocine/resolve/main/"
    "allocine/validation-00000-of-00001.parquet"
)
MODELE = RACINE / "models" / "sentiment.joblib"
METRIQUES = RACINE / "models" / "metrics.json"
SEUIL_F1 = 0.85
GRAINE = 42


def charger(allocine: bool) -> tuple[pd.DataFrame, str]:
    if allocine:
        df = pd.read_parquet(URL_ALLOCINE)
        df["label"] = df["label"].map({0: "negative", 1: "positive"})
        return df[["review", "label"]].dropna(), "allocine"
    if not DEMO.exists():
        raise SystemExit("data/demo_reviews.csv absent : lancez d'abord python src/make_demo.py")
    return pd.read_csv(DEMO), "demo"


def construire_pipeline(ngram_max: int = 2, min_df: int = 2, graine: int = GRAINE) -> Pipeline:
    """Vectoriseur et modèle dans un seul objet : la même transformation
    s'applique forcément à l'entraînement et en production."""
    if not isinstance(ngram_max, int) or isinstance(ngram_max, bool) or ngram_max < 1:
        raise ValueError("ngram_max doit être supérieur ou égal à 1")
    if not isinstance(min_df, int) or isinstance(min_df, bool) or min_df < 1:
        raise ValueError("min_df doit être supérieur ou égal à 1")
    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, ngram_max), min_df=min_df, sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=graine)),
    ])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allocine", action="store_true", help="utiliser le jeu public Allociné")
    parser.add_argument("--prepared", action="store_true", help="utiliser data/prepared")
    parser.add_argument("--mlflow-project", action="store_true", help="marquer le lancement MLflow Project")
    parser.add_argument("--ngram-max", type=int, help="valeur maximale des ngrammes")
    parser.add_argument("--min-df", type=int, help="fréquence minimale des termes")
    parser.add_argument("--seed", type=int, help="graine aléatoire")
    args = parser.parse_args()

    params = {}
    params_path = RACINE / "params.yaml"
    if params_path.exists():
        with params_path.open("r", encoding="utf-8") as fichier:
            params = YAML(typ="safe").load(fichier)["train"]
    ngram_max = args.ngram_max if args.ngram_max is not None else params.get("ngram_max", 2)
    min_df = args.min_df if args.min_df is not None else params.get("min_df", 2)
    graine = args.seed if args.seed is not None else params.get("seed", GRAINE)

    if args.prepared:
        train_df = pd.read_csv(RACINE / "data" / "prepared" / "train.csv")
        test_df = pd.read_csv(RACINE / "data" / "prepared" / "test.csv")
        X_train, y_train = train_df["review"], train_df["label"]
        X_test, y_test = test_df["review"], test_df["label"]
        source = "demo"
    else:
        df, source = charger(args.allocine)
        X_train, X_test, y_train, y_test = train_test_split(
            df["review"], df["label"], test_size=0.25, random_state=graine, stratify=df["label"]
        )
    print(f"Source : {source}, {len(X_train) + len(X_test)} avis "
          f"({(y_train == 'negative').sum()} négatifs)")
    print(f"{len(X_train)} avis d'entraînement, {len(X_test)} de test")

    pipeline = construire_pipeline(ngram_max=ngram_max, min_df=min_df, graine=graine)
    pipeline.fit(X_train, y_train)
    print(f"Vocabulaire : {len(pipeline.named_steps['tfidf'].vocabulary_)} termes")

    rapport = classification_report(y_test, pipeline.predict(X_test), output_dict=True, zero_division=0)
    f1 = rapport["macro avg"]["f1-score"]
    print(f"F1 macro sur le jeu de test : {f1:.3f} (seuil {SEUIL_F1})")

    MODELE.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, MODELE)
    metriques = {
        "source": source,
        "date": date.today().isoformat(),
        "n_train": len(X_train),
        "n_test": len(X_test),
        "f1_macro": round(f1, 4),
        "accuracy": round(rapport["accuracy"], 4),
        "recall_negative": round(rapport["negative"]["recall"], 4),
        "seuil_f1": SEUIL_F1,
    }
    METRIQUES.write_text(json.dumps(metriques, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("sentiment-app")
    with mlflow.start_run(run_name="dvc-exp" if args.prepared else "train"):
        mlflow.log_params({"ngram_max": ngram_max, "min_df": min_df, "seed": graine,
                           "source": source})
        mlflow.log_metrics({"f1_macro": round(f1, 4), "accuracy": round(rapport["accuracy"], 4)})
        mlflow.sklearn.log_model(pipeline, "model")
        run_id = mlflow.active_run().info.run_id

    print(f"Modèle : {MODELE.relative_to(RACINE)}")
    print(f"Métriques : {METRIQUES.relative_to(RACINE)} (versionné dans Git, contrairement au modèle)")
    print(f"F1 macro (test) : {f1:.4f} | run MLflow : {run_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

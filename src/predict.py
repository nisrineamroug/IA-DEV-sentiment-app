#!/usr/bin/env python
"""Prédiction unitaire : la fonction que l'API de la semaine 3 appellera.

Usage :
  python src/predict.py "Livraison rapide, très satisfait"
  >>> from predict import predict ; predict("texte")
"""
import sys
import argparse
import os
from functools import lru_cache
from pathlib import Path

import joblib
import mlflow.sklearn

MODELE = Path(__file__).resolve().parents[1] / "models" / "sentiment.joblib"


@lru_cache(maxsize=1)
def charger_modele():
    """Chargé une seule fois par processus, pas à chaque appel."""
    if not MODELE.exists():
        raise FileNotFoundError("models/sentiment.joblib absent : lancez python src/train.py")
    return joblib.load(MODELE)


def predict(texte: str) -> dict:
    """Renvoie {'label': 'positive'|'negative', 'score': float}."""
    if not isinstance(texte, str) or not texte.strip():
        raise ValueError("texte vide")
    pipeline = charger_modele()
    etiquette = pipeline.predict([texte])[0]
    score = float(pipeline.predict_proba([texte]).max())
    return {"label": etiquette, "score": round(score, 4)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registre", action="store_true", help="charger models:/sentiment@champion")
    parser.add_argument("textes", nargs="+")
    args = parser.parse_args()

    pipeline = None
    if args.registre:
        uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
        mlflow.set_tracking_uri(uri)
        pipeline = mlflow.sklearn.load_model("models:/sentiment@champion")
        for texte in args.textes:
            etiquette = pipeline.predict([texte])[0]
            score = float(pipeline.predict_proba([texte]).max())
            print(f"{etiquette}\t{texte}")
        return 0

    for texte in args.textes:
        resultat = predict(texte)
        print(f"{resultat['label']}\t{texte}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

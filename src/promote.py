#!/usr/bin/env python
"""Promote the best completed MLflow run to the sentiment champion alias."""
import os
import sys
from pathlib import Path

import mlflow
from mlflow import MlflowClient
from ruamel.yaml import YAML

RACINE = Path(__file__).resolve().parents[1]
PARAMS = RACINE / "params.yaml"


def lire_seuil() -> float:
    with PARAMS.open("r", encoding="utf-8") as fichier:
        params = YAML(typ="safe").load(fichier)
    return float(params["promote"]["min_f1"])


def main() -> int:
    uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(uri)
    experiment = mlflow.get_experiment_by_name("sentiment-app")
    if experiment is None:
        print("Refusé : expérience sentiment-app absente")
        return 1

    runs = mlflow.search_runs(
        experiment_ids=[experiment.experiment_id],
        filter_string="attributes.status = 'FINISHED'",
        order_by=["metrics.f1_macro DESC"],
        output_format="list",
    )
    if not runs:
        print("Refusé : aucun run terminé")
        return 1

    meilleur = runs[0]
    score = float(meilleur.data.metrics["f1_macro"])
    seuil = lire_seuil()
    if score < seuil:
        print(f"Refusé : F1 {score:.4f} < seuil {seuil:.2f} (run {meilleur.info.run_id})")
        return 1

    client = MlflowClient(tracking_uri=uri)
    name = "sentiment"
    try:
        client.create_registered_model(name)
    except mlflow.exceptions.MlflowException:
        pass
    source = f"runs:/{meilleur.info.run_id}/model"
    model_version = client.create_model_version(name=name, source=source, run_id=meilleur.info.run_id)
    client.set_registered_model_alias(name=name, alias="champion", version=model_version.version)
    print(f"Successfully registered model '{name}'.")
    print(f"Created version '{model_version.version}' of model '{name}'.")
    print(f"Promu : version {model_version.version} (F1 {score:.4f}, run {meilleur.info.run_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Generate or reopen the synthetic dataset and train saved SQLite demo models."""
from pathlib import Path
import argparse
import json

from colorimetry_ml import generate_synthetic
from dataset_store import connection, create_dataset, import_manifest, init_database, inventory, train_from_database


def prepare_demo(directory):
    directory = Path(directory)
    manifest = directory / "synthetic" / "manifest.csv"
    database = directory / "santevation.sqlite"
    if not manifest.exists():
        generate_synthetic(manifest.parent)
    init_database(database)
    matches = [dataset for dataset in inventory(database)["datasets"]
               if dataset["name"] == "Synthetic demo v1" and dataset["status"] == "active"]
    if len(matches) > 1:
        raise ValueError("Multiple demo collections exist. Select an explicit dataset ID using dataset_store.py.")
    dataset_id = matches[0]["id"] if matches else create_dataset(database, "Synthetic demo v1", "synthetic")
    added = import_manifest(database, dataset_id, manifest)
    print(f"Database: {database.resolve()}")
    print(f"Dataset ID: {dataset_id}; newly imported samples: {added}")
    for indicator in ("hardness", "chlorine"):
        with connection(database) as conn:
            count = conn.execute("SELECT count(*) FROM samples WHERE dataset_id=? AND indicator=?",
                                 (dataset_id, indicator)).fetchone()[0]
            previous = conn.execute("""SELECT id,report_json FROM training_runs
                WHERE dataset_id=? AND indicator=? AND status='complete'
                ORDER BY created_utc DESC LIMIT 1""", (dataset_id, indicator)).fetchone()
        if previous and json.loads(previous["report_json"])["rows"] == count:
            run_id = previous["id"]
            report = json.loads(previous["report_json"])
        else:
            result = train_from_database(database, dataset_id, indicator)
            run_id, report = result["run_id"], result["report"]
        print(f"{indicator}: model run {run_id}; synthetic test MAE {report['held_out_mae_ppm']:.2f} ppm")
    return database


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent.parent / "data")
    arguments = parser.parse_args()
    prepare_demo(arguments.data_dir)

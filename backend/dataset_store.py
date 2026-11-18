"""Portable SQLite sample/model store for the colour-to-ppm prototype."""
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
import argparse
import csv
import hashlib
import io
import json
import sqlite3
import tempfile
import uuid

import joblib
from PIL import Image, ImageOps
from colorimetry_ml import FIELDS, REFERENCES, extract_features, train, predict

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_info(version INTEGER NOT NULL);
INSERT INTO schema_info SELECT 1 WHERE NOT EXISTS(SELECT 1 FROM schema_info);
CREATE TABLE IF NOT EXISTS datasets(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL CHECK(origin IN ('synthetic','real')),
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','archived')),
 predecessor_id TEXT REFERENCES datasets(id), created_utc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS images(
 id INTEGER PRIMARY KEY, sha256 TEXT UNIQUE NOT NULL, filename TEXT NOT NULL,
 width INTEGER NOT NULL, height INTEGER NOT NULL, content BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS samples(
 id INTEGER PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES datasets(id),
 image_id INTEGER NOT NULL REFERENCES images(id), indicator TEXT NOT NULL CHECK(indicator IN ('hardness','chlorine')),
 ppm REAL NOT NULL CHECK(ppm>=0), group_id TEXT NOT NULL, roi_json TEXT NOT NULL,
 metadata_json TEXT NOT NULL, created_utc TEXT NOT NULL,
 UNIQUE(dataset_id,image_id,indicator,roi_json));
CREATE TABLE IF NOT EXISTS training_runs(
 id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES datasets(id), indicator TEXT NOT NULL,
 created_utc TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('running','complete','failed')),
 report_json TEXT, model BLOB, model_sha256 TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS run_samples(
 run_id TEXT NOT NULL REFERENCES training_runs(id), sample_id INTEGER NOT NULL REFERENCES samples(id),
 split TEXT NOT NULL CHECK(split IN ('training','validation','test')),
 snapshot_json TEXT NOT NULL, PRIMARY KEY(run_id,sample_id));
"""


def now_utc():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection(database):
    database = Path(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_database(database):
    with connection(database) as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT version FROM schema_info").fetchone()[0] != 1:
            raise ValueError("Unsupported database schema version")


def create_dataset(database, name, origin="synthetic"):
    if origin not in ("synthetic", "real") or not name.strip():
        raise ValueError("A name and synthetic/real origin are required")
    init_database(database)
    identifier = uuid.uuid4().hex
    with connection(database) as conn:
        conn.execute("INSERT INTO datasets(id,name,origin,created_utc) VALUES(?,?,?,?)",
                     (identifier, name.strip(), origin, now_utc()))
    return identifier


def get_dataset(conn, dataset_id, active=False):
    row = conn.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown dataset ID")
    if active and row["status"] != "active":
        raise ValueError("Dataset is archived; choose the new active dataset")
    return row


def import_manifest(database, dataset_id, manifest):
    """Transactional import: labels are ground truth; rerunning identical imports is a no-op."""
    manifest = Path(manifest)
    with manifest.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not set(FIELDS).issubset(reader.fieldnames or []):
            raise ValueError("Manifest missing required columns")
        rows = list(reader)
    # Reuse the existing validation including finite labels and image/group leakage,
    # but permit incremental small batches (training still requires sufficient groups).
    added = 0
    with connection(database) as conn:
        dataset = get_dataset(conn, dataset_id, active=True)
        for row in rows:
            if row["origin"] != dataset["origin"] or row["indicator"] not in REFERENCES:
                raise ValueError("Dataset origin/indicator mismatch")
            ppm = float(row["ppm"])
            import math
            if not math.isfinite(ppm) or ppm < 0 or not row["group"].strip():
                raise ValueError("Need finite nonnegative ppm and a sample group")
            values = [row[key].strip() for key in ("x", "y", "width", "height")]
            if any(values) and not all(values):
                raise ValueError("Supply every ROI coordinate or leave all blank")
            roi = tuple(int(value) for value in values) if all(values) else None
            roi_json = json.dumps(roi)
            path = manifest.parent / row["image"]
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            extract_features(path, roi)  # validates image, transparency and bounds
            with Image.open(io.BytesIO(content)) as original:
                width, height = ImageOps.exif_transpose(original).size
            conn.execute("INSERT OR IGNORE INTO images(sha256,filename,width,height,content) VALUES(?,?,?,?,?)",
                         (digest, path.name, width, height, content))
            image_id = conn.execute("SELECT id FROM images WHERE sha256=?", (digest,)).fetchone()[0]
            conflict = conn.execute("SELECT group_id FROM samples WHERE dataset_id=? AND image_id=? AND group_id<>?",
                                    (dataset_id, image_id, row["group"].strip())).fetchone()
            if conflict:
                raise ValueError("Same source image assigned to different groups (leakage)")
            existing = conn.execute("SELECT ppm,group_id FROM samples WHERE dataset_id=? AND image_id=? AND indicator=? AND roi_json=?",
                                    (dataset_id, image_id, row["indicator"], roi_json)).fetchone()
            if existing:
                if existing["ppm"] != ppm or existing["group_id"] != row["group"].strip():
                    raise ValueError("Conflicting label/group for an existing image region")
                continue
            metadata = {key: value for key, value in row.items() if key not in FIELDS and key is not None}
            metadata["source_filename"] = path.name
            conn.execute("INSERT INTO samples(dataset_id,image_id,indicator,ppm,group_id,roi_json,metadata_json,created_utc) VALUES(?,?,?,?,?,?,?,?)",
                         (dataset_id, image_id, row["indicator"], ppm, row["group"].strip(), roi_json,
                          json.dumps(metadata), now_utc()))
            added += 1
    return added


def inventory(database):
    with connection(database) as conn:
        datasets = [dict(row) for row in conn.execute("""SELECT d.*,count(s.id) AS samples,
            count(DISTINCT s.group_id) AS groups FROM datasets d LEFT JOIN samples s ON s.dataset_id=d.id
            GROUP BY d.id ORDER BY d.created_utc""")]
        runs = [dict(row) for row in conn.execute("SELECT id,dataset_id,indicator,status,created_utc FROM training_runs ORDER BY created_utc")]
    return {"datasets": datasets, "training_runs": runs}


def train_from_database(database, dataset_id, indicator, seed=42):
    if indicator not in REFERENCES:
        raise ValueError("Choose hardness or chlorine")
    run_id = uuid.uuid4().hex
    with connection(database) as conn:
        dataset = get_dataset(conn, dataset_id, active=True)
        rows = [dict(row) for row in conn.execute("""SELECT s.*,i.sha256,i.filename,i.content
            FROM samples s JOIN images i ON i.id=s.image_id
            WHERE dataset_id=? AND indicator=? ORDER BY s.id""", (dataset_id, indicator))]
        conn.execute("INSERT INTO training_runs(id,dataset_id,indicator,created_utc,status) VALUES(?,?,?,?,'running')",
                     (run_id, dataset_id, indicator, now_utc()))
    try:
        # Materialise a consistent snapshot, not mutable source file paths.
        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            manifest = temporary / "manifest.csv"
            manifest_rows = []
            for row in rows:
                if hashlib.sha256(row["content"]).hexdigest() != row["sha256"]:
                    raise ValueError("Stored image checksum mismatch")
                relative = f"images/{row['image_id']}-{row['sha256']}{Path(row['filename']).suffix}"
                path = temporary / relative
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(row["content"])
                roi = json.loads(row["roi_json"])
                manifest_rows.append(dict(zip(FIELDS, [relative, indicator, row["ppm"], row["group_id"],
                                                       dataset["origin"], *(roi if roi else [""]*4)])))
            with manifest.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(manifest_rows)
            bundle = train(manifest, indicator, temporary / "models", seed)
            bundle["report"].update({"database_dataset_id": dataset_id, "database_run_id": run_id})
            stream = io.BytesIO()
            joblib.dump(bundle, stream)
            model_bytes = stream.getvalue()
            test_predictions = (temporary / "models" / f"{indicator}_test_predictions.csv").read_text(encoding="utf-8")
        report = bundle["report"]
        report["test_predictions_csv"] = test_predictions
        with connection(database) as conn:
            conn.execute("UPDATE training_runs SET status='complete',report_json=?,model=?,model_sha256=? WHERE id=?",
                         (json.dumps(report), model_bytes, hashlib.sha256(model_bytes).hexdigest(), run_id))
            split_for_group = {group: split for split, groups in report["split_groups"].items() for group in groups}
            for row in rows:
                snapshot = {key: row[key] for key in ("id", "image_id", "sha256", "indicator", "ppm", "group_id", "roi_json", "metadata_json")}
                conn.execute("INSERT INTO run_samples VALUES(?,?,?,?)",
                             (run_id, row["id"], split_for_group[row["group_id"]], json.dumps(snapshot)))
        return {"run_id": run_id, "report": report}
    except Exception as error:
        with connection(database) as conn:
            conn.execute("UPDATE training_runs SET status='failed',error=? WHERE id=?", (str(error), run_id))
        raise


def predict_from_database(database, run_id, image, roi=None):
    """Only open databases you trust: their saved joblib models are executable objects."""
    with connection(database) as conn:
        row = conn.execute("""SELECT r.*,d.status AS dataset_status FROM training_runs r
            JOIN datasets d ON d.id=r.dataset_id WHERE r.id=?""", (run_id,)).fetchone()
        if row is None or row["status"] != "complete":
            raise ValueError("Choose a completed training run")
        if row["dataset_status"] != "active":
            raise ValueError("Model belongs to an archived dataset; train the fresh dataset first")
        content = row["model"]
        if hashlib.sha256(content).hexdigest() != row["model_sha256"]:
            raise ValueError("Saved model checksum mismatch")
        bundle = joblib.load(io.BytesIO(content))
    return {"run_id": run_id, **predict(bundle, image, roi)}


def start_fresh(database, dataset_id, name):
    """Archive one dataset and create an empty successor atomically. No records are erased."""
    if not name.strip():
        raise ValueError("Name the new dataset")
    identifier = uuid.uuid4().hex
    with connection(database) as conn:
        old = get_dataset(conn, dataset_id, active=True)
        conn.execute("UPDATE datasets SET status='archived' WHERE id=?", (dataset_id,))
        conn.execute("INSERT INTO datasets(id,name,origin,predecessor_id,created_utc) VALUES(?,?,?,?,?)",
                     (identifier, name.strip(), old["origin"], dataset_id, now_utc()))
    return identifier


def backup_database(database, destination):
    """SQLite-consistent standalone export including image bytes and saved models."""
    destination = Path(destination)
    if destination.exists():
        raise ValueError("Backup destination already exists; choose a new filename")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Reserve the destination exclusively to avoid accidental overwrites.
    with destination.open("xb"):
        pass
    with connection(database) as source:
        with sqlite3.connect(destination) as target:
            source.backup(target)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    create = sub.add_parser("create")
    create.add_argument("name")
    create.add_argument("--origin", choices=["synthetic", "real"], default="synthetic")
    ingest = sub.add_parser("import")
    ingest.add_argument("dataset_id")
    ingest.add_argument("manifest")
    fit = sub.add_parser("train")
    fit.add_argument("dataset_id")
    fit.add_argument("indicator", choices=REFERENCES)
    infer = sub.add_parser("predict")
    infer.add_argument("run_id")
    infer.add_argument("image")
    infer.add_argument("--roi", nargs=4, type=int)
    backup = sub.add_parser("backup")
    backup.add_argument("destination")
    reset = sub.add_parser("start-fresh")
    reset.add_argument("dataset_id")
    reset.add_argument("name")
    args = parser.parse_args()
    init_database(args.database)
    if args.command == "create":
        result = create_dataset(args.database, args.name, args.origin)
    elif args.command == "import":
        result = {"added": import_manifest(args.database, args.dataset_id, args.manifest)}
    elif args.command == "train":
        result = train_from_database(args.database, args.dataset_id, args.indicator)
    elif args.command == "predict":
        result = predict_from_database(args.database, args.run_id, args.image, args.roi)
    elif args.command == "backup":
        result = str(backup_database(args.database, args.destination))
    elif args.command == "start-fresh":
        result = start_fresh(args.database, args.dataset_id, args.name)
    else:
        result = inventory(args.database)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

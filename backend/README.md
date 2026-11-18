# Python training and SQLite backend

This directory provides the local data and model layer for Colorimetry Analyzer. It contains the shared feature extractor, synthetic generator, scikit-learn estimators and portable SQLite store.

## Setup

From the repository root:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
.venv/Scripts/python backend/prepare_demo.py
```

`prepare_demo.py` creates 600 synthetic images across two indicators and three variants per base concentration. It imports them into SQLite and trains one hardness model and one chlorine model. Repeating the command reuses identical samples and matching completed runs. Use explicit training commands below to run a new experiment.

The local `data/santevation.sqlite` file contains original image bytes, known concentration labels, specimen groups, region coordinates, metadata, trained model bytes, reports and per-run sample/split snapshots. The repository ignores generated data, SQLite files, fitted models and virtual environments. A fresh clone recreates the synthetic example with the setup command.

## Inspect and predict

```powershell
.venv/Scripts/python backend/dataset_store.py data/santevation.sqlite list
.venv/Scripts/python backend/dataset_store.py data/santevation.sqlite predict RUN_ID data/synthetic/images/chlorine-base-0025-v0.png
```

Replace `RUN_ID` with the chlorine run ID printed by setup or `list`. A different pad image can be supplied. For an uncropped photo, add `--roi X Y WIDTH HEIGHT` using coordinates after EXIF orientation. The prediction includes ppm, indicator, synthetic/real origin and applicable feature-range warnings.

## Add data and retrain

```powershell
.venv/Scripts/python backend/dataset_store.py data/santevation.sqlite create "Real samples v1" --origin real
.venv/Scripts/python backend/dataset_store.py data/santevation.sqlite import DATASET_ID real_samples/manifest.csv
.venv/Scripts/python backend/dataset_store.py data/santevation.sqlite train DATASET_ID hardness
```

The manifest columns are `image,indicator,ppm,group,origin,x,y,width,height`. Paths are relative to the manifest. Use true known concentrations for real samples and keep repeated captures of a physical sample in one group. Leave all ROI fields blank for cropped pads. All regions from one photograph must share a group. The loader requires 15 groups and three concentration values per indicator as an operational floor. The sample count needed for a useful scientific evaluation depends on the experiment.

Synthetic and real collections remain separate. Training splits whole groups into development and test sets, compares ridge regression with a random forest using a validation split, refits the selected method on development samples, and saves the evaluated model and its provenance. Models trained from the demonstration colours require validation on real strips.

## Transfer and start fresh

```powershell
.venv/Scripts/python backend/dataset_store.py data/santevation.sqlite backup data/transfer.sqlite
.venv/Scripts/python backend/dataset_store.py data/santevation.sqlite start-fresh DATASET_ID "Synthetic demo v2"
```

Transfer a consistent backup plus this source code and the recorded Python dependencies. The database holds its own images and models. Only load trusted databases/model files because joblib deserialisation can execute code.

Starting fresh archives one collection and creates an empty successor, preserving historical samples and runs. Archived models are refused for ordinary predictions. Other collections are unaffected. Use a real-origin collection for real samples. Commercial retention and permanent deletion would need their own implementation.

## Frontend integration

The Next.js frontend is served from `frontend/`. A future Python HTTP API can call `inventory`, `train_from_database` and `predict_from_database` to expose database functions to that frontend. Predictions must use this extractor consistently because the existing browser estimator applies different pixel filtering. The current backend is operated through Python functions, commands or the notebook.

## Checks

```powershell
.venv/Scripts/python -m unittest discover -s backend -p "test_*.py"
```

The tests exercise grouped training, model reloads, invalid image rejection, transactional imports, origin separation, portable backups and archived-collection behaviour. The notebook test executes its ordinary Python cells locally.

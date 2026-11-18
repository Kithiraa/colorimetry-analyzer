# Colorimetry Analyzer

A test-strip image analyser with a React/Next.js frontend and Python colour-to-ppm training tools.

Read [the plain-language ML notes](ML_EXPLAINED.md) for an explanation of training, the measured errors and what the synthetic results demonstrate.

The [meeting PDF](docs/ml-results/Colorimetry_ML_Error_Graphs.pdf) presents the error graphs and learning curves. [Experiment findings](docs/ml-results/README.md) include the measured sensitivity results and reproduction commands.

## Repository layout

- `frontend/` contains the image viewer, editable colour regions and browser reference estimator.
- `backend/` contains synthetic image generation, scikit-learn training, SQLite storage and prediction commands.
- `notebooks/` contains the self-contained Jupyter/Google Colab training demonstration.
- `data/` holds local databases and generated data. Git ignores this directory.

## Frontend

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. See [frontend setup](frontend/README.md) for Cloudflare Pages configuration.

## Python backend tools

Run these commands from the repository root with Python 3.11:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
.venv/Scripts/python backend/prepare_demo.py
```

The demo generates 600 labelled synthetic pad crops, imports them into `data/santevation.sqlite`, and saves separate hardness and chlorine models in that database. It prints the dataset and model run IDs. See [backend usage](backend/README.md) for predictions, transfer and dataset management.

The backend currently provides Python functions and command-line tools. Connecting the frontend's selected regions to these models requires a Python HTTP API and frontend integration. The frontend currently uses its existing browser reference estimator.

## Cloudflare Pages

Keep the Pages root directory set to `frontend`, the build command `npm run build`, and the output directory `out`. Python code and the notebook are maintained alongside the frontend in this repository. The Pages static build serves the frontend. Public access to the Python prediction functions requires a separately deployed backend.

## Notebook

Open [the training notebook](notebooks/Santevation_Colorimetry_Training.ipynb) in Jupyter or upload it to Google Colab. It includes the implementation and can regenerate its synthetic dataset. Use the backend commands for the shared local database, or export the notebook's database and copy it to `data/` for continued local use.

## Evaluation

```powershell
.venv/Scripts/python -m unittest discover -s backend -p "test_*.py"
```

Current models use provisional synthetic RGB-to-ppm curves derived from demo references. Evaluation measures performance on that generator. Accuracy on real strips needs evaluation using independent samples with known concentrations.

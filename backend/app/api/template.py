
from fastapi import APIRouter
from fastapi.responses import FileResponse
from huggingface_hub import hf_hub_download
from starlette.background import BackgroundTask
from pathlib import Path
import tempfile
import os
import joblib
import pandas as pd

router = APIRouter(
    prefix="/predict",
    tags=["Template"]
)

# Hugging Face model repository
MODEL_REPO = "Deepthi2488/intrusion-detection-model"

# Download features.pkl from Hugging Face
features_path = hf_hub_download(
    repo_id=MODEL_REPO,
    filename="features.pkl"
)

# Load feature names
features = joblib.load(features_path)


@router.get("/template")
def download_template():

    df = pd.DataFrame(columns=features)

    # Create a temporary CSV file
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".csv",
        prefix="prediction_template_",
        delete=False,
        encoding="utf-8",
        newline=""
    ) as temp_file:

        df.to_csv(temp_file, index=False)
        template_path = temp_file.name

    return FileResponse(
        path=template_path,
        filename="prediction_template.csv",
        media_type="text/csv",
        background=BackgroundTask(os.unlink, template_path)
    )

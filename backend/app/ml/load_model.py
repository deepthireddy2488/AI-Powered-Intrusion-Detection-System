
import joblib
from huggingface_hub import hf_hub_download

# Public Hugging Face model repository
MODEL_REPO = "Deepthi2488/intrusion-detection-model"

# Download trained Random Forest model
random_forest_path = hf_hub_download(
    repo_id=MODEL_REPO,
    filename="random_forest.pkl"
)

# Download label encoder
label_encoder_path = hf_hub_download(
    repo_id=MODEL_REPO,
    filename="label_encoder.pkl"
)

# Load model files
random_forest_model = joblib.load(random_forest_path)
label_encoder = joblib.load(label_encoder_path)

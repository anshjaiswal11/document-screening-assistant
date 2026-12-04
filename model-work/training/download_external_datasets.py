"""Download the approved external datasets into model-work/datasets/external.

The KYC image dataset is kept for research only until its licence/provenance is
independently approved. Do not upload or commit the downloaded files.
"""
from pathlib import Path

from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1] / "datasets" / "external"
REPOS = [
    "adwaith06/indic-synthetic-profiles",
    "maskflow-ai/indiapii-bench",
    "Jwalit/kyc-document-extraction-vlm",
]

for repo in REPOS:
    target = ROOT / repo.replace("/", "__")
    snapshot_download(repo_id=repo, repo_type="dataset", local_dir=target)
    print(f"Downloaded {repo}")

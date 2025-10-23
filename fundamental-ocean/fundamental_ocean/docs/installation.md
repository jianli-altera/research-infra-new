# Installation Guide

## Installation from Google Cloud Artifact Registry

### Prerequisites
- Google Cloud CLI installed and configured
- Access to the `fundamental-labs` project
- Python 3.8+

### Installation

```bash
uv pip install --extra-index-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi fundamental-ocean
```

### Authentication

```bash
gcloud auth login
gcloud config set project fundamental-labs
```

## Installation from Source

```bash
git clone https://github.com/lyfegame/research-infra.git
cd research-infra
pip install -e .
```

## Package Information
- **Package Name**: fundamental-ocean
- **Repository**: Google Cloud Artifact Registry
- **Project ID**: fundamental-labs
- **Location**: us-central1

# Publishing Guide

### Authenticate

```bash
gcloud auth application-default login
```

### Build the Package

```bash
python -m build
```

### Upload to Artifact Registry

```bash
twine upload --repository-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi dist/*
```

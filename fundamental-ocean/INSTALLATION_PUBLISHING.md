# Installation Guide

This guide covers different ways to install the `fundamental-ocean` package.

## Installation from Google Cloud Artifact Registry

### Prerequisites

1. Google Cloud CLI installed and configured
2. Access to the `fundamental-labs` project
3. Python 3.8+ installed

### Recommended: One-time Installation

Install directly with the extra index URL (you need to have authentication to Google Cloud as below)

```bash
# assume you are in a venv
uv pip install --extra-index-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi fundamental-ocean
```

### Authentication Required Installation

If you need authentication (for private packages):

1. Authenticate with Google Cloud:

   ```bash
   gcloud auth login
   gcloud config set project fundamental-labs
   gcloud config get-value project
   ```

2. Install the package:

   ```bash
   uv pip install --extra-index-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi/simple/ fundamental-ocean
   ```

3. (Optional) Install the authentication helper if simple authentication above doesn't work:

   ```bash
   uv pip install keyring keyrings.google-artifactregistry-auth
   ```

## Installation from Source

### Development Installation

For development or if you want the latest code:

```bash
git clone https://github.com/altera-ai/fundamental-ocean.git
cd fundamental-ocean
pip install -e .
```

### Build from Source

To build and install from source:

```bash
git clone https://github.com/altera-ai/fundamental-ocean.git
cd fundamental-ocean
uv pip install build
python -m build
uv pip install dist/fundamental_ocean-*.whl
```

## Verification

Verify the installation:

```bash
# Check if the package is installed
uv pip list | grep fundamental-ocean

# Test the CLI commands
ocean --help
fundamental-ocean --help

# Run a simple test
ocean examples
```

## Virtual Environment Installation

It's recommended to install in a virtual environment:

```bash
# Create virtual environment
uv venv
source ./.venv/bin/activate

# Install the package
uv pip install --extra-index-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi fundamental-ocean

# Verify installation
ocean --help
```

## Troubleshooting

### Authentication Issues

If you get authentication errors:

```bash
# Re-authenticate
gcloud auth login

# alternatively
gcloud auth application-default login
```

### Package Not Found

If pip can't find the package:

1. Verify the extra index URL is correct
2. Check your internet connection
3. Ensure you have access to the GCP project

## Upgrading

To upgrade to the latest version:

```bash
uv pip install --upgrade --extra-index-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi fundamental-ocean
```

## Uninstalling

To uninstall the package:

```bash
uv pip uninstall fundamental-ocean
```

## Package Information

- **Package Name**: fundamental-ocean
- **Repository**: Google Cloud Artifact Registry
- **Project ID**: fundamental-labs
- **Repository Name**: python-packages
- **Location**: us-central1
- **Index URL**: https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi

# Publishing Guide

### 0. Authenticate

```bash
gcloud auth application-default login
```

### 1. Build the Package

```bash
# From the project root directory
python -m build
```

This creates both wheel (`.whl`) and source distribution (`.tar.gz`) files in the `dist/` directory.

### 2. Upload to Artifact Registry

```bash
twine upload --repository-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi dist/*
```

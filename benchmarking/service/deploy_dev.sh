#!/bin/bash

# Load environment variables from benchmarking/.env file
if [ -f benchmarking/.env ]; then
    source benchmarking/.env
fi

# Accept environment parameters with defaults
MODAL_ENV="${MODAL_ENV:-longdev}"
export SHORTCUT_RUNNER_APP_NAME="${SHORTCUT_RUNNER_APP_NAME:-benchmark-service}"
export VERIFICATION_APP_NAME="${VERIFICATION_APP_NAME:-verification-api}"

# Parse command line arguments
DEPLOY_APP_ONLY=false
while [[ "$#" -gt 0 ]]; do
    case $1 in
        --app) DEPLOY_APP_ONLY=true ;;
        *) echo "Unknown parameter: $1"; exit 1 ;;
    esac
    shift
done

echo "Deploying benchmark API with app name: $SHORTCUT_RUNNER_APP_NAME to environment: $MODAL_ENV"
modal deploy benchmarking/service/app.py::app --env "$MODAL_ENV"

if [ "$DEPLOY_APP_ONLY" = false ]; then
    echo "Deploying verification API with app name: $VERIFICATION_APP_NAME to environment: $MODAL_ENV"
    modal deploy benchmarking/service/app.py::verification_app --env "$MODAL_ENV"

    echo "Initializing playwright queue..."
    modal run --env "$MODAL_ENV" benchmarking/service/app.py::initialize_playwright_queue
fi

#!/bin/bash

# Load environment variables from benchmarking/.env file
if [ -f benchmarking/.env ]; then
    source benchmarking/.env
fi

# Check required environment variables
if [ -z "$MODAL_ENV" ]; then
    echo "Error: MODAL_ENV environment variable is required"
    exit 1
fi

if [ -z "$SHORTCUT_RUNNER_APP_NAME" ]; then
    echo "Error: SHORTCUT_RUNNER_APP_NAME environment variable is required" 
    exit 1
fi

if [ -z "$VERIFICATION_APP_NAME" ]; then
    echo "Error: VERIFICATION_APP_NAME environment variable is required"
    exit 1
fi

export SHORTCUT_RUNNER_APP_NAME
export VERIFICATION_APP_NAME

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

#!/bin/bash

# Accept environment parameters with defaults
MODAL_ENV="${MODAL_ENV:-longdev}"
export SHORTCUT_RUNNER_APP_NAME="${SHORTCUT_RUNNER_APP_NAME:-benchmark-service}"
export VERIFICATION_APP_NAME="${VERIFICATION_APP_NAME:-verification-api}"

echo "Deploying benchmark API with app name: $SHORTCUT_RUNNER_APP_NAME to environment: $MODAL_ENV"
modal deploy benchmarking/service/app.py::app --env "$MODAL_ENV"

echo "Deploying verification API with app name: $VERIFICATION_APP_NAME to environment: $MODAL_ENV"
modal deploy benchmarking/service/app.py::verification_app --env "$MODAL_ENV"

echo "Initializing playwright queue..."
modal run --env "$MODAL_ENV" benchmarking/service/app.py::initialize_playwright_queue

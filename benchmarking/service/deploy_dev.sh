#!/bin/bash

echo "Deploying benchmark API..."
modal deploy benchmarking/service/app.py::app --env longdev

echo "Deploying verification API..."
modal deploy benchmarking/service/app.py::verification_app --env longdev

echo "Initializing playwright queue..."
modal run --env longdev benchmarking/service/app.py::initialize_playwright_queue

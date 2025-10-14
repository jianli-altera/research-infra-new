#!/bin/bash

echo "Deploying benchmark API..."
modal deploy benchmarking/service/main.py::app --env longdev

echo "Deploying verification API..."
modal deploy benchmarking/service/main.py::verification_app --env longdev

echo "Initializing playwright queue..."
modal run --env longdev benchmarking/service/main.py::initialize_playwright_queue
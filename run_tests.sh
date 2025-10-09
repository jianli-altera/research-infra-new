#!/bin/bash

# Test runner script for Ocean
# Run this before commits and in CI/CD pipeline

set -e

echo "🧪 Running Ocean Tests"
echo "====================================="
echo ""

# Install test dependencies if needed
if ! python -m pytest --version > /dev/null 2>&1; then
    echo "📦 Installing test dependencies..."
    pip install pytest pytest-cov
fi

# Run tests with coverage
echo "🔍 Running integration tests..."
python -m pytest tests/integration/ \
    --verbose \
    --tb=short \
    --cov=fundamental_ocean/db \
    --cov-report=term-missing \
    --cov-report=html:htmlcov

# Check if tests passed
if [ $? -eq 0 ]; then
    echo ""
    echo "✅ All tests passed!"
    echo ""
    echo "📊 Coverage report generated in htmlcov/index.html"

    # Show summary
    python -m pytest tests/integration/ --co -q | head -20

    echo ""
    echo "📈 Test Summary:"
    echo "  - Basic Write Operations: ✓"
    echo "  - Atomic Operations: ✓"
    echo "  - Transaction Support: ✓"
    echo "  - Query Integration: ✓"
else
    echo ""
    echo "❌ Tests failed. Please fix the issues above."
    exit 1
fi
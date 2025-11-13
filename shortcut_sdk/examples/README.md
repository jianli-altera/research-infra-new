# Shortcut Spreadsheet API Examples

Examples for working with the Shortcut Spreadsheet API using Python or curl.

## Choose Your Approach

### 🐍 Python SDK (Recommended)

Best for Python applications. High-level API with automatic session management.

**Get Started:**
```bash
# Install from local path (development)
pip install -e /path/to/fundamental-ocean/shortcut_sdk

# Or install from GitHub
pip install git+https://github.com/yourusername/fundamental-ocean.git#subdirectory=shortcut_sdk

# Run examples
python python/basic_usage.py
```

**Examples:**
- [`python/basic_usage.py`](python/basic_usage.py) - Start here! Basic operations (2 min)
- [`python/session_management.py`](python/session_management_example.py) - Multi-sheet, formulas, concurrent sessions (10 min)
- [`python/load_test.py`](python/load_test_example.py) - Production load testing (30 min)

---

### 🌐 HTTP/Curl

Best for non-Python languages, testing, or understanding the raw API.

**Get Started:**
```bash
# Start local server
pnpm dev

# See curl/README.md for examples
```

**Examples:**
- [`curl/basic_usage_curl.md`](curl/basic_usage_curl.md) - Start here! Cell operations and formulas
- [`curl/agent_queries_curl.md`](curl/agent_queries_curl.md) - Run AI agent queries

**Full Guide:** [`curl/README.md`](curl/README.md)

---

## Quick Start

### Python (30 seconds)

```python
from shortcut_sdk import WorkbookClient

# Choose your base URL:
# Local: "http://localhost:3000"
# Remote: "https://fairies-dev--spreadsheet-session-api-session-api.modal.run"
BASE_URL = "http://localhost:3000"

with WorkbookClient(BASE_URL) as client:
    # Set a cell value
    client.execute('''async function execute() {
        workbook.getActiveSheet().setCell("D1", 42);
    }''')

    # Read it back
    result = client.execute('''async function execute() {
        console.log(workbook.getActiveSheet().getCell("D1"));
    }''')
    print(f"Cell D1: {result}")  # Cell D1: 42
```

### Curl (30 seconds)

```bash
# Choose your base URL:
# Local: BASE_URL="http://localhost:3000"
# Remote: BASE_URL="https://fairies-dev--spreadsheet-session-api-session-api.modal.run"
BASE_URL="http://localhost:3000"

# Create session
SESSION=$(curl -s -X POST "${BASE_URL}/sessions" \
  -H "Content-Type: application/json" \
  -d '{"spreadsheet_type": "spreadjs"}' | jq -r '.sessionId')

# Set cell D1
curl -X POST "${BASE_URL}/sessions/$SESSION/execute_code" \
  -H "Content-Type: application/json" \
  -d '{"code": "async function execute() { workbook.getActiveSheet().setCell(\"D1\", 42); }"}'

# Clean up
curl -X DELETE "${BASE_URL}/sessions/$SESSION"
```

---

## What Can You Do?

- ✅ Read/write cell values
- ✅ Execute formulas (SUM, arithmetic, etc.)
- ✅ Multi-sheet workbooks
- ✅ Cross-sheet formulas (`=Sheet1!A1`)
- ✅ Upload/download Excel files
- ✅ Run AI agent queries
- ✅ Concurrent sessions (multi-user)
- ✅ Load testing

---

## Need Help?

1. **Start simple:** Try `python/basic_usage.py` or `curl/basic_usage.md`
2. **Read the guides:** Each example has detailed comments
3. **Check curl/README.md:** Comprehensive API documentation
4. **Issues?** See troubleshooting sections in each guide

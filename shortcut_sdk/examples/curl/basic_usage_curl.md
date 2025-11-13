# Basic Usage Example - Curl Version

This document converts the `basic_usage.py` Python example to equivalent curl commands.

## Prerequisites

1. Set the server URL - choose one:
   ```bash
   # Local (requires: pnpm dev)
   SERVER_URL="http://localhost:3000"

   # Remote service
   SERVER_URL="https://fairies-dev--spreadsheet-session-api-session-api.modal.run"
   ```

## Step-by-Step Curl Commands

### 1. Create a Session

First, create a new session on the server:

```bash
curl -X POST "${SERVER_URL}/sessions" \
  -H "Content-Type: application/json" \
  -d '{
    "spreadsheet_type": "spreadjs"
  }'
```

**Response example:**
```json
{
  "sessionId": "abc123def456..."
}
```

**Save the session ID for subsequent requests:**
```bash
SESSION_ID="abc123def456..."
```

---

### 2. Get Active Sheet Name

Execute JavaScript code to get the active sheet name:

```bash
curl -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "async function execute() { var sheet = workbook.getActiveSheet(); console.log(sheet.getName()); }"
  }'
```

**Response example:**
```json
{
  "success": true,
  "result": "Sheet1"
}
```

---

### 3. Set Cell A1 to 42

Set a cell value:

```bash
curl -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "async function execute() { workbook.getActiveSheet().setCell(\"A1\", 42); }"
  }'
```

**Response example:**
```json
{
  "success": true,
  "result": null
}
```

---

### 4. Read Cell A1

Read the cell value back:

```bash
curl -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "async function execute() { console.log(workbook.getActiveSheet().getCell(\"A1\")); }"
  }'
```

**Response example:**
```json
{
  "success": true,
  "result": "42"
}
```

---

### 5. Set Multiple Cells with Different Types

Set multiple cells with different data types:

```bash
curl -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "async function execute() { var sheet = workbook.getActiveSheet(); sheet.setCell(\"B1\", \"Hello\"); sheet.setCell(\"B2\", 3.14); sheet.setCell(\"B3\", true); }"
  }'
```

**Response example:**
```json
{
  "success": true,
  "result": null
}
```

---

### 6. Set Formula in C1

Set a formula:

```bash
curl -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "async function execute() { workbook.getActiveSheet().setCell(\"C1\", \"=A1*2\"); }"
  }'
```

**Response example:**
```json
{
  "success": true,
  "result": null
}
```

---

### 7. Read Formula Result

Read the calculated formula result:

```bash
curl -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "async function execute() { console.log(workbook.getActiveSheet().getCell(\"C1\")); }"
  }'
```

**Response example:**
```json
{
  "success": true,
  "result": "84"
}
```

---

### 8. Close the Session

Clean up by closing the session:

```bash
curl -X DELETE "${SERVER_URL}/sessions/${SESSION_ID}"
```

**Response example:**
```json
{
  "success": true
}
```

---

## Complete Shell Script

Here's a complete shell script that runs all the operations:

```bash
#!/bin/bash

# Choose your server URL:
# Local: SERVER_URL="http://localhost:3000"
# Remote: SERVER_URL="https://fairies-dev--spreadsheet-session-api-session-api.modal.run"
SERVER_URL="http://localhost:3000"

echo "=== Phase 1: Direct HTTP Client (Curl) ==="
echo ""

# 1. Create session
echo "Connecting to ${SERVER_URL}..."
RESPONSE=$(curl -s -X POST "${SERVER_URL}/sessions" \
  -H "Content-Type: application/json" \
  -d '{"spreadsheet_type": "spreadjs"}')

SESSION_ID=$(echo $RESPONSE | grep -o '"sessionId":"[^"]*"' | cut -d'"' -f4)
echo "Connected! Session ID: ${SESSION_ID}"
echo ""

# 2. Get active sheet name
echo "1. Get active sheet name:"
RESULT=$(curl -s -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{"code": "async function execute() { var sheet = workbook.getActiveSheet(); console.log(sheet.getName()); }"}')
echo "   Active sheet: $(echo $RESULT | grep -o '"result":"[^"]*"' | cut -d'"' -f4)"
echo ""

# 3. Set cell A1 to 42
echo "2. Set cell A1 to 42:"
curl -s -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{"code": "async function execute() { workbook.getActiveSheet().setCell(\"A1\", 42); }"}' > /dev/null
echo "   Done!"
echo ""

# 4. Read cell A1
echo "3. Read cell A1:"
RESULT=$(curl -s -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{"code": "async function execute() { console.log(workbook.getActiveSheet().getCell(\"A1\")); }"}')
echo "   Cell A1 = $(echo $RESULT | grep -o '"result":"[^"]*"' | cut -d'"' -f4)"
echo ""

# 5. Set multiple cells
echo "4. Set multiple cells:"
curl -s -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{"code": "async function execute() { var sheet = workbook.getActiveSheet(); sheet.setCell(\"B1\", \"Hello\"); sheet.setCell(\"B2\", 3.14); sheet.setCell(\"B3\", true); }"}' > /dev/null
echo "   Set B1='Hello', B2=3.14, B3=true"
echo ""

# 6. Set formula
echo "5. Set formula in C1 (=A1*2):"
curl -s -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{"code": "async function execute() { workbook.getActiveSheet().setCell(\"C1\", \"=A1*2\"); }"}' > /dev/null

RESULT=$(curl -s -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{"code": "async function execute() { console.log(workbook.getActiveSheet().getCell(\"C1\")); }"}')
echo "   C1 = $(echo $RESULT | grep -o '"result":"[^"]*"' | cut -d'"' -f4)"
echo ""

echo "✓ All operations completed successfully!"

# 7. Close session
curl -s -X DELETE "${SERVER_URL}/sessions/${SESSION_ID}" > /dev/null
echo ""
echo "✓ Session closed"
```

---

## API Endpoint Summary

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/sessions` | Create a new session |
| POST | `/sessions/{sessionId}/execute_code` | Execute JavaScript code |
| DELETE | `/sessions/{sessionId}` | Close a session |

---

## Notes

1. **Session Management**: The session is created at the start and must be closed at the end to clean up resources.

2. **JavaScript Execution**: All operations are done by executing JavaScript code that has access to the `workbook` object (GrapeCity SpreadJS Workbook).

3. **Result Format**: The `execute_code` endpoint returns a JSON object with:
   - `success`: boolean indicating if execution succeeded
   - `result`: the value returned by the JavaScript (if any)
   - `error`: error message (if execution failed)

4. **Escaping**: When using curl with JSON, you need to escape quotes in the JavaScript code (`\"` instead of `"`).

5. **Console.log**: In the Python SDK, values printed with `console.log()` are captured and returned as the result. The same applies when using curl.

# Agent Queries with Curl

This guide shows how to run AI agent queries using curl. Agent queries allow you to ask natural language questions about your spreadsheet data.

## Prerequisites

```bash
# Choose your base URL:
# Local (requires: pnpm dev)
BASE_URL="http://localhost:3000"

# Remote service
# BASE_URL="https://fairies-dev--spreadsheet-session-api-session-api.modal.run"

# Agent URL (optional, will use default if not provided)
AGENT_URL="https://staging-agent.fundamentalresearch.ai"
```

---

## Quick Example: Run a Query

### 1. Create Session with Agent URL

```bash
SESSION=$(curl -s -X POST "${BASE_URL}/sessions" \
  -H "Content-Type: application/json" \
  -d "{
    \"spreadsheet_type\": \"spreadjs\",
    \"agent_url\": \"${AGENT_URL}\"
  }" | jq -r '.sessionId')

echo "Session ID: ${SESSION}"
```

### 2. Upload a File (Optional)

If you have an Excel file to work with:

```bash
# Encode file to base64
BASE64_CONTENT=$(base64 -i your_file.xlsx | tr -d '\n')

# Upload to session
curl -X POST "${BASE_URL}/sessions/${SESSION}/upload" \
  -H "Content-Type: application/json" \
  -d "{
    \"filename\": \"your_file.xlsx\",
    \"base64\": \"${BASE64_CONTENT}\"
  }"
```

### 3. Start an Agent Query

```bash
QUERY="What is the total revenue?"

RESPONSE=$(curl -s -X POST "${BASE_URL}/sessions/${SESSION}/run_agent_query" \
  -H "Content-Type: application/json" \
  -d "{
    \"query\": \"${QUERY}\"
  }")

QUERY_ID=$(echo $RESPONSE | jq -r '.queryId')
echo "Query ID: ${QUERY_ID}"
```

**Response example:**
```json
{
  "success": true,
  "queryId": "abc123-def456-..."
}
```

### 4. Poll for Query Status

Queries run asynchronously, so you need to poll for completion:

```bash
while true; do
  STATUS_RESPONSE=$(curl -s -X GET \
    "${BASE_URL}/sessions/${SESSION}/agent_queries/${QUERY_ID}")

  STATUS=$(echo $STATUS_RESPONSE | jq -r '.query.status')
  echo "Status: ${STATUS}"

  if [ "$STATUS" = "completed" ]; then
    echo "Query completed!"
    echo $STATUS_RESPONSE | jq '.query'
    break
  fi

  if [ "$STATUS" = "error" ]; then
    echo "Query failed!"
    echo $STATUS_RESPONSE | jq '.query.error'
    break
  fi

  sleep 5  # Poll every 5 seconds
done
```

**Status values:**
- `running` - Query is still processing
- `completed` - Query finished successfully
- `error` - Query failed

### 5. Clean Up

```bash
curl -X DELETE "${BASE_URL}/sessions/${SESSION}"
```

---

## Complete Working Example

```bash
#!/bin/bash

# Choose your base URL:
# Local: BASE_URL="http://localhost:3000"
# Remote: BASE_URL="https://fairies-dev--spreadsheet-session-api-session-api.modal.run"
BASE_URL="http://localhost:3000"

AGENT_URL="https://staging-agent.fundamentalresearch.ai"
QUERY="What is the total revenue?"

echo "=== Agent Query Example ==="
echo ""

# 1. Create session
echo "1. Creating session..."
SESSION=$(curl -s -X POST "${BASE_URL}/sessions" \
  -H "Content-Type: application/json" \
  -d "{
    \"spreadsheet_type\": \"spreadjs\",
    \"agent_url\": \"${AGENT_URL}\"
  }" | jq -r '.sessionId')
echo "   Session: ${SESSION}"
echo ""

# 2. Upload file (optional - replace with your file)
if [ -f "data.xlsx" ]; then
  echo "2. Uploading file..."
  BASE64_CONTENT=$(base64 -i data.xlsx | tr -d '\n')
  curl -s -X POST "${BASE_URL}/sessions/${SESSION}/upload" \
    -H "Content-Type: application/json" \
    -d "{
      \"filename\": \"data.xlsx\",
      \"base64\": \"${BASE64_CONTENT}\"
    }" > /dev/null
  echo "   ✓ File uploaded"
  echo ""
fi

# 3. Start query
echo "3. Starting query: '${QUERY}'"
RESPONSE=$(curl -s -X POST "${BASE_URL}/sessions/${SESSION}/run_agent_query" \
  -H "Content-Type: application/json" \
  -d "{
    \"query\": \"${QUERY}\"
  }")

QUERY_ID=$(echo $RESPONSE | jq -r '.queryId')
echo "   Query ID: ${QUERY_ID}"
echo ""

# 4. Poll for completion
echo "4. Waiting for query to complete..."
START_TIME=$(date +%s)
MAX_WAIT=300  # 5 minutes

while true; do
  STATUS_RESPONSE=$(curl -s -X GET \
    "${BASE_URL}/sessions/${SESSION}/agent_queries/${QUERY_ID}")

  STATUS=$(echo $STATUS_RESPONSE | jq -r '.query.status')
  ELAPSED=$(($(date +%s) - START_TIME))

  echo "   Status: ${STATUS} (${ELAPSED}s)"

  if [ "$STATUS" = "completed" ]; then
    echo ""
    echo "✓ Query completed!"
    echo ""
    echo "Result:"
    echo $STATUS_RESPONSE | jq '.query.result'
    break
  fi

  if [ "$STATUS" = "error" ]; then
    echo ""
    echo "✗ Query failed!"
    ERROR=$(echo $STATUS_RESPONSE | jq -r '.query.error')
    echo "Error: ${ERROR}"
    break
  fi

  if [ $ELAPSED -gt $MAX_WAIT ]; then
    echo ""
    echo "✗ Query timed out after ${MAX_WAIT}s"
    break
  fi

  sleep 5
done

# 5. Clean up
echo ""
echo "5. Closing session..."
curl -s -X DELETE "${BASE_URL}/sessions/${SESSION}" > /dev/null
echo "   ✓ Session closed"
echo ""
echo "=== Done ==="
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/sessions` | Create session (include `agent_url` in body) |
| POST | `/sessions/{id}/upload` | Upload Excel file |
| POST | `/sessions/{id}/run_agent_query` | Start an agent query |
| GET | `/sessions/{id}/agent_queries/{queryId}` | Get query status |
| DELETE | `/sessions/{id}` | Close session |

---

## Query Parameters

### Starting a Query

```json
{
  "query": "Your natural language question",
  "agent_url": "https://agent.example.com"  // optional
}
```

### Query Status Response

```json
{
  "query": {
    "queryId": "abc123...",
    "status": "running",      // "running", "completed", "error"
    "result": null,           // Available when status is "completed"
    "error": null             // Available when status is "error"
  }
}
```

---

## Example Queries

Here are some example natural language queries you can ask:

```bash
# Financial analysis
"What is the total revenue for Q1?"
"Show me the top 5 products by sales"
"Calculate the profit margin for each category"

# Data extraction
"What are the column headers in this spreadsheet?"
"How many rows of data are there?"
"What is the value in cell A1?"

# Calculations
"Sum all values in column B"
"What is the average of the Revenue column?"
"Find the maximum value in the Sales sheet"

# Analysis
"Which month had the highest sales?"
"Create a summary of expenses by category"
"Compare Q1 and Q2 performance"
```

---

## Tips

1. **Poll Interval**: Use 5-second intervals for polling to avoid overwhelming the server

2. **Timeouts**: Set reasonable timeouts (e.g., 5-10 minutes) depending on data size

3. **File Upload**: Files must be base64 encoded and use the correct filename

4. **Query Clarity**: More specific questions get better results
   - Good: "What is the total revenue in column B?"
   - Less good: "What's the total?"

5. **Error Handling**: Always check for `error` status and handle timeouts

6. **Session Management**: Always close sessions when done to free resources

---

## Troubleshooting

### Query Returns Error

```bash
# Check the error message
STATUS_RESPONSE=$(curl -s -X GET \
  "${BASE_URL}/sessions/${SESSION}/agent_queries/${QUERY_ID}")
echo $STATUS_RESPONSE | jq '.query.error'
```

### Query Times Out

- Increase `MAX_WAIT` timeout
- Check if the query is too complex
- Verify the agent URL is accessible

### Upload Fails

```bash
# Verify file exists
ls -lh your_file.xlsx

# Check base64 encoding
BASE64_CONTENT=$(base64 -i your_file.xlsx | tr -d '\n')
echo ${#BASE64_CONTENT}  # Should show length > 0
```

### Session Not Found

- Verify session was created successfully
- Check session ID is correct
- Session may have expired (create a new one)

---

## Next Steps

- **More Examples**: See [basic_usage_curl.md](basic_usage_curl.md) for cell operations
- **Full API Guide**: See [README.md](README.md) for complete API reference
- **Python SDK**: Use [Python examples](../python/) for easier integration

# Curl Examples - Shortcut Spreadsheet API

This directory contains curl-based examples for interacting with the Shortcut Spreadsheet API, converted from the Python SDK examples.

## Overview

These examples demonstrate how to use the Shortcut Spreadsheet API directly via HTTP/curl, without needing the Python SDK. This is useful for:

- Understanding the underlying API endpoints
- Integrating from languages other than Python
- Debugging API issues
- Testing API endpoints directly
- Building custom clients

## Examples

### 1. [Basic Usage](./basic_usage_curl.md) - **Start Here!**

The simplest example demonstrating fundamental operations:

- Creating and managing sessions
- Executing JavaScript code in the spreadsheet context
- Reading and writing cell values
- Using formulas

**Complexity**: ⭐ Easy
**Time**: ~2 minutes
**Best for**: Learning the API basics

**Quick start:**
```bash
# Start the headless server
pnpm dev

# Run the example script
bash examples/basic_usage_curl.md
```

---

### 2. [Session Management](./session_management_curl.md)

More advanced examples showing:

- Single sheet workbooks with formulas (SUM, arithmetic)
- Multi-sheet workbooks with cross-sheet formulas
- Session isolation (concurrent users)
- Error handling and recovery
- Concurrent sessions

**Complexity**: ⭐⭐ Intermediate
**Time**: ~10 minutes
**Best for**: Understanding multi-user scenarios and complex workbooks

---

### 3. [Load Testing](./load_test_curl.md)

Production-ready load testing workflow:

- Multi-service integration (Session API, Benchmark API, Verification API)
- File upload/download operations
- Long-running agent queries with polling
- Result verification
- Concurrent test execution
- Performance metrics

**Complexity**: ⭐⭐⭐ Advanced
**Time**: ~10-30 minutes per test
**Best for**: Load testing and production integration testing

---

## API Architecture

### Core Endpoints

All examples use these primary Session API endpoints:

| Method | Endpoint | Description |
|--------|----------|-------------|
| **POST** | `/sessions` | Create a new session with a spreadsheet |
| **POST** | `/sessions/{id}/execute_code` | Execute JavaScript in the spreadsheet context |
| **POST** | `/sessions/{id}/upload` | Upload an Excel file to the session |
| **GET** | `/sessions/{id}/download` | Download the current spreadsheet |
| **POST** | `/sessions/{id}/run_agent_query` | Start an AI agent query |
| **GET** | `/sessions/{id}/agent_queries/{queryId}` | Poll agent query status |
| **DELETE** | `/sessions/{id}` | Close session and cleanup resources |

### Session Lifecycle

```
1. Create Session
   POST /sessions
   → Returns sessionId

2. (Optional) Upload File
   POST /sessions/{id}/upload
   → Loads Excel file into session

3. Execute Operations
   POST /sessions/{id}/execute_code
   → Run JavaScript code
   → Access workbook object
   → Read/write cells, formulas, sheets

4. (Optional) Run Agent Query
   POST /sessions/{id}/run_agent_query
   → Start AI agent query
   → Poll GET /sessions/{id}/agent_queries/{queryId}
   → Wait for completion

5. (Optional) Download Results
   GET /sessions/{id}/download
   → Get modified spreadsheet

6. Close Session
   DELETE /sessions/{id}
   → Cleanup resources
```

---

## Prerequisites

### 1. Tools Required

- **curl**: HTTP client (pre-installed on macOS/Linux)
- **jq**: JSON parser (for advanced examples)
  ```bash
  # macOS
  brew install jq

  # Ubuntu/Debian
  sudo apt-get install jq

  # CentOS/RHEL
  sudo yum install jq
  ```
- **base64**: File encoding (pre-installed)

### 2. Server Setup

For basic and session management examples:
```bash
# Start local development server
pnpm dev
```

For load testing:
- Access to production/staging API endpoints
- Valid authentication credentials (if required)

---

## Quick Reference

### Create a Session

```bash
SERVER_URL="http://localhost:3000"

RESPONSE=$(curl -s -X POST "${SERVER_URL}/sessions" \
  -H "Content-Type: application/json" \
  -d '{"spreadsheet_type": "spreadjs"}')

SESSION_ID=$(echo $RESPONSE | jq -r '.sessionId')
```

### Execute JavaScript

```bash
curl -X POST "${SERVER_URL}/sessions/${SESSION_ID}/execute_code" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "async function execute() { workbook.getActiveSheet().setCell(\"A1\", 42); }"
  }'
```

### Close Session

```bash
curl -X DELETE "${SERVER_URL}/sessions/${SESSION_ID}"
```

---

## Tips and Best Practices

### 1. Session Management

- **Always close sessions**: Use `DELETE /sessions/{id}` when done
- **Reuse sessions**: Create once, execute multiple operations
- **Isolated sessions**: Each session has its own workbook state
- **Timeouts**: Set appropriate timeouts for long-running operations

### 2. Error Handling

- **Check response status**: Always verify `success: true`
- **Handle errors gracefully**: Sessions remain active after JavaScript errors
- **Retry logic**: Implement retries for network failures
- **Cleanup on error**: Always close sessions, even on error

### 3. File Operations

- **Base64 encoding**: Files must be base64 encoded for upload
- **Remove line breaks**: Use `base64 -i file.xlsx | tr -d '\n'`
- **File size limits**: Be aware of size limits for uploads
- **Stream downloads**: Use streaming for large downloads

### 4. Performance

- **Concurrent sessions**: Run multiple sessions in parallel for load testing
- **Poll intervals**: Use 5-second intervals for query polling
- **Batch operations**: Combine multiple cell operations in one execute call
- **Minimize roundtrips**: Execute complex operations in single JavaScript block

### 5. Debugging

- **Use console.log**: Output intermediate values for debugging
- **Test locally first**: Use local dev server before hitting production
- **Save files**: Keep input/output files for debugging
- **Check logs**: Review server logs for detailed error information

---

## Comparison: Python SDK vs Curl

| Feature | Python SDK | Curl |
|---------|-----------|------|
| **Ease of use** | ⭐⭐⭐⭐⭐ High-level API | ⭐⭐⭐ Low-level HTTP |
| **Setup** | `pip install shortcut-sdk` | No installation needed |
| **Context manager** | Automatic cleanup | Manual cleanup required |
| **Error handling** | Python exceptions | HTTP status codes |
| **Type safety** | Python types + hints | JSON strings |
| **Debugging** | Python debugger | curl verbose mode |
| **Best for** | Python applications | Any language, testing |

---

## Troubleshooting

### Connection Refused

```bash
# Check if server is running
curl http://localhost:3000/health

# Start the server
pnpm dev
```

### Session Not Found

```bash
# Verify session ID is correct
echo $SESSION_ID

# Check session wasn't already closed
# Create a new session if needed
```

### JSON Parsing Errors

```bash
# Escape quotes in JavaScript code
curl ... -d '{"code": "sheet.setCell(\"A1\", 42)"}'

# Or use heredoc for complex code
curl ... -d @- <<'EOF'
{
  "code": "async function execute() { ... }"
}
EOF
```

### Base64 Encoding Issues

```bash
# Remove line breaks from base64 output
BASE64_CONTENT=$(base64 -i file.xlsx | tr -d '\n')

# Verify encoding
echo $BASE64_CONTENT | base64 -d > decoded.xlsx
```

---

## Next Steps

1. **Start with basics**: Read [basic_usage_curl.md](./basic_usage_curl.md)
2. **Run the script**: Execute the provided shell scripts
3. **Modify examples**: Adapt to your use case
4. **Explore API**: Try different JavaScript operations
5. **Build integration**: Create your own client in any language

---

## Additional Resources

- [Python SDK Documentation](../README.md)
- [API Documentation](https://docs.tryshortcut.ai)
- [GrapeCity SpreadJS Docs](https://www.grapecity.com/spreadjs/docs)
- [Curl Documentation](https://curl.se/docs/)

---

## Contributing

Found an issue or have a suggestion? Please open an issue or submit a PR!

---

## License

Same as the parent project.

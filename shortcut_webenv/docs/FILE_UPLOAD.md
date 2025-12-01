# File Upload API Documentation

## Overview

The file upload endpoint allows users with local files to upload them to a SpreadJS session's VM storage and receive a `file://` URL that can be used in subsequent operations.

This solves the problem where users have local files (e.g., `/Users/john/data.xlsx`) but the SpreadJS session runs in a remote VM that cannot access the user's local filesystem.

## Workflow

```
User's Local Machine          Session API                 Sandbox VM
        │                          │                           │
        │  1. Upload File           │                           │
        │─────────────────────────▶ │                           │
        │   (multipart/form-data)   │  2. Forward to VM         │
        │                           │──────────────────────────▶│
        │                           │                           │ 3. Save to volume
        │                           │                           │    /data/{session_id}/
        │                           │  4. Return file:// URL    │
        │                           │◀──────────────────────────│
        │  5. Return file:// URL    │                           │
        │◀──────────────────────────│                           │
        │                           │                           │
        │  6. Use file:// URL       │                           │
        │    in subsequent requests │                           │
```

## API Endpoint

### Upload File

**Endpoint:** `POST /sessions/{session_id}/upload_file`

**Description:** Upload a file to the session's VM storage and receive a `file://` URL.

**Parameters:**
- `session_id` (path): The session ID
- `file` (form-data): The file to upload

**Request:**
```http
POST /sessions/my-session-123/upload_file HTTP/1.1
Content-Type: multipart/form-data

------WebKitFormBoundary
Content-Disposition: form-data; name="file"; filename="data.xlsx"
Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet

[binary file content]
------WebKitFormBoundary--
```

**Response:**
```json
{
  "status": "success",
  "file_url": "file:///data/my-session-123/a1b2c3d4-e5f6-7890-abcd-ef1234567890.xlsx",
  "file_path": "/data/my-session-123/a1b2c3d4-e5f6-7890-abcd-ef1234567890.xlsx",
  "filename": "data.xlsx",
  "size": 245678
}
```

**Response Fields:**
- `status`: Always "success" on successful upload
- `file_url`: The `file://` URL that can be used in `init_file_url` or `file_uploads` parameters
- `file_path`: The absolute path within the VM's filesystem
- `filename`: The original filename
- `size`: File size in bytes

**Status Codes:**
- `200 OK`: File uploaded successfully
- `404 Not Found`: Session not found
- `503 Service Unavailable`: Tunnel URL not available for session
- `504 Gateway Timeout`: Upload timed out (> 2 minutes)
- `502 Bad Gateway`: Failed to communicate with sandbox

## Usage Examples

### Python with httpx

```python
import httpx

# Upload file
with open("/Users/john/documents/data.xlsx", "rb") as f:
    response = httpx.post(
        "https://api.example.com/sessions/my-session-123/upload_file",
        files={"file": f}
    )
    response.raise_for_status()
    result = response.json()

file_url = result["file_url"]  # "file:///data/my-session-123/uuid.xlsx"

# Use the file URL in user input
response = httpx.post(
    "https://api.example.com/sessions/my-session-123/user_input",
    json={
        "user_query": "Analyze this data",
        "file_uploads": [file_url]
    }
)
```

### Python with requests

```python
import requests

# Upload file
with open("./my-local-file.xlsx", "rb") as f:
    response = requests.post(
        "https://api.example.com/sessions/my-session-123/upload_file",
        files={"file": ("my-local-file.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    )
    response.raise_for_status()
    result = response.json()

print(f"Uploaded as: {result['file_url']}")
```

### cURL

```bash
# Upload file
curl -X POST "https://api.example.com/sessions/my-session-123/upload_file" \
  -F "file=@/Users/john/documents/data.xlsx"

# Response:
# {
#   "status": "success",
#   "file_url": "file:///data/my-session-123/uuid.xlsx",
#   ...
# }

# Use the file URL
curl -X POST "https://api.example.com/sessions/my-session-123/user_input" \
  -H "Content-Type: application/json" \
  -d '{
    "user_query": "Analyze the data",
    "file_uploads": ["file:///data/my-session-123/uuid.xlsx"]
  }'
```

### JavaScript with fetch

```javascript
// Upload file
const formData = new FormData();
formData.append('file', fileInput.files[0]);

const uploadResponse = await fetch(
  'https://api.example.com/sessions/my-session-123/upload_file',
  {
    method: 'POST',
    body: formData
  }
);

const uploadResult = await uploadResponse.json();
const fileUrl = uploadResult.file_url;

// Use the file URL
const queryResponse = await fetch(
  'https://api.example.com/sessions/my-session-123/user_input',
  {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      user_query: 'Analyze this data',
      file_uploads: [fileUrl]
    })
  }
);
```

## File Storage Details

### Storage Location

Files are stored in the session's directory on the VM's mounted volume:
```
/data/{session_id}/{uuid}.{extension}
```

For example:
```
/data/my-session-123/a1b2c3d4-e5f6-7890-abcd-ef1234567890.xlsx
```

### File Naming

- Files are assigned a UUID-based unique name to avoid collisions
- Original file extension is preserved
- Original filename is returned in the response for reference

### File Lifecycle

- **Created**: When uploaded via this endpoint
- **Accessible**: Throughout the session's lifetime
- **Deleted**: When the session is terminated or VM is stopped
- **Persistent**: Stored on Modal volume, survives container restarts

## Use Cases

### 1. Upload File Before Querying

```python
# 1. Create session
httpx.post("https://api/sessions", json={"session_id": "abc", "api_url": "..."})

# 2. Upload file
result = httpx.post("https://api/sessions/abc/upload_file", files={"file": open("data.xlsx", "rb")})
file_url = result.json()["file_url"]

# 3. Query with uploaded file
httpx.post("https://api/sessions/abc/user_input", json={
    "user_query": "Sum column A",
    "file_uploads": [file_url]
})
```

### 2. Upload Multiple Files

```python
file_urls = []

for file_path in ["sales_2023.xlsx", "sales_2024.xlsx"]:
    with open(file_path, "rb") as f:
        result = httpx.post(f"https://api/sessions/abc/upload_file", files={"file": f})
        file_urls.append(result.json()["file_url"])

# Use all files in query
httpx.post("https://api/sessions/abc/user_input", json={
    "user_query": "Compare sales",
    "file_uploads": file_urls
})
```

### 3. Re-use Uploaded Files

```python
# Upload once
result = httpx.post("https://api/sessions/abc/upload_file", files={"file": open("data.xlsx", "rb")})
file_url = result.json()["file_url"]

# Use multiple times
httpx.post("https://api/sessions/abc/user_input", json={
    "user_query": "Calculate sum",
    "file_uploads": [file_url]
})

httpx.post("https://api/sessions/abc/user_input", json={
    "user_query": "Calculate average",
    "file_uploads": [file_url]
})
```

## Limitations

1. **Session must exist**: Files can only be uploaded to existing sessions
2. **File size**: Limited by HTTP client timeout (default 2 minutes) and network bandwidth
3. **Storage**: Files are stored in VM's volume, limited by volume capacity
4. **Lifecycle**: Files are deleted when session ends
5. **No pre-session upload**: Cannot upload files before creating a session (use HTTP URLs for `init_file_url` in that case)

## Error Handling

### Session Not Found
```python
try:
    response = httpx.post("https://api/sessions/invalid/upload_file", ...)
except httpx.HTTPStatusError as e:
    if e.response.status_code == 404:
        print("Session not found - create session first")
```

### Upload Timeout
```python
try:
    response = httpx.post(
        "https://api/sessions/abc/upload_file",
        files={"file": large_file},
        timeout=120.0  # Increase timeout for large files
    )
except httpx.TimeoutException:
    print("Upload timed out - file might be too large")
```

### Tunnel Unavailable
```python
try:
    response = httpx.post("https://api/sessions/abc/upload_file", ...)
except httpx.HTTPStatusError as e:
    if e.response.status_code == 503:
        print("VM tunnel not available - session might be starting up")
```

## Security Considerations

1. **File validation**: No automatic virus scanning or content validation
2. **File type**: Any file type can be uploaded
3. **Access control**: Files are scoped to session, but no additional access controls
4. **Cleanup**: Files are automatically deleted when session ends

## Best Practices

1. **Check file size**: Validate file size on client before uploading
2. **Handle errors**: Implement proper error handling for network issues
3. **Use timeouts**: Set appropriate timeouts for large file uploads
4. **Store file URLs**: Save returned `file_url` for later use within the session
5. **Clean up**: Terminate sessions when done to free up storage

## See Also

- [Session API Documentation](./SESSION_API.md)
- [User Input API Documentation](./USER_INPUT_API.md)
- [Example Code](../examples/file_upload_example.py)

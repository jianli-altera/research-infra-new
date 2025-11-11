"""
Example: Upload local files and use them in SpreadJS sessions

This example demonstrates how to upload local files to a SpreadJS session
and use the returned file:// URLs in subsequent operations.
"""

import httpx

# Configuration
SESSION_API_URL = "https://api.example.com"  # Replace with your session API URL
SESSION_ID = "my-session-123"
API_URL = "https://pr-sc-2442.shortcut.ai"  # Replace with your SpreadJS frontend URL


def create_session_example():
    """Example 1: Create a session without an initial file"""
    response = httpx.post(
        f"{SESSION_API_URL}/sessions",
        json={
            "session_id": SESSION_ID,
            "api_url": API_URL,
            # No init_file_url - we'll upload files later
        },
    )
    response.raise_for_status()
    print(f"Session created: {response.json()}")


def upload_file_example():
    """Example 2: Upload a local file and get a file:// URL"""
    # Upload your local Excel file
    with open("/Users/john/documents/data.xlsx", "rb") as f:
        response = httpx.post(
            f"{SESSION_API_URL}/sessions/{SESSION_ID}/upload_file",
            files={"file": f},
        )
        response.raise_for_status()
        result = response.json()

    print(f"File uploaded successfully!")
    print(f"  file_url: {result['file_url']}")
    print(f"  file_path: {result['file_path']}")
    print(f"  filename: {result['filename']}")
    print(f"  size: {result['size']} bytes")

    # The file_url can now be used in subsequent operations
    return result["file_url"]


def user_input_with_uploaded_file_example(file_url: str):
    """Example 3: Use uploaded file in user input"""
    response = httpx.post(
        f"{SESSION_API_URL}/sessions/{SESSION_ID}/user_input",
        json={
            "user_query": "Analyze the sales data in column A",
            "file_uploads": [file_url],  # Use the file:// URL from upload
        },
    )
    response.raise_for_status()
    result = response.json()
    print(f"User input result: {result}")


def complete_workflow_example():
    """Complete workflow: Create session, upload file, use it"""

    # Step 1: Create session
    print("Step 1: Creating session...")
    create_session_example()

    # Step 2: Upload local file
    print("\nStep 2: Uploading local file...")
    file_url = upload_file_example()

    # Step 3: Use the uploaded file
    print("\nStep 3: Using uploaded file in query...")
    user_input_with_uploaded_file_example(file_url)

    print("\nWorkflow complete!")


def multiple_files_example():
    """Example 4: Upload multiple files"""
    local_files = [
        "/Users/john/documents/sales_2023.xlsx",
        "/Users/john/documents/sales_2024.xlsx",
    ]

    file_urls = []
    for file_path in local_files:
        print(f"Uploading {file_path}...")
        with open(file_path, "rb") as f:
            response = httpx.post(
                f"{SESSION_API_URL}/sessions/{SESSION_ID}/upload_file",
                files={"file": f},
            )
            response.raise_for_status()
            result = response.json()
            file_urls.append(result["file_url"])
            print(f"  Uploaded as: {result['file_url']}")

    # Now use all uploaded files
    print(f"\nUsing all uploaded files...")
    response = httpx.post(
        f"{SESSION_API_URL}/sessions/{SESSION_ID}/user_input",
        json={
            "user_query": "Compare sales data between both files",
            "file_uploads": file_urls,  # All file:// URLs
        },
    )
    response.raise_for_status()
    print(f"Query result: {response.json()}")


async def async_upload_example():
    """Example 5: Async file upload with httpx.AsyncClient"""
    async with httpx.AsyncClient() as client:
        # Upload file asynchronously
        with open("/Users/john/documents/data.xlsx", "rb") as f:
            response = await client.post(
                f"{SESSION_API_URL}/sessions/{SESSION_ID}/upload_file",
                files={"file": f},
                timeout=120.0,  # 2 minute timeout for large files
            )
            response.raise_for_status()
            result = response.json()

        print(f"File uploaded: {result['file_url']}")
        return result["file_url"]


if __name__ == "__main__":
    # Run the complete workflow example
    complete_workflow_example()

"""
Example: Upload local files and use them in SpreadJS sessions

This example demonstrates how to upload local files to a SpreadJS session
and use the returned file:// URLs in subsequent operations.
"""

import httpx

# Configuration
SESSION_API_URL = "https://fairies-dev--feitongyang-spreadsheet-session-api.modal.run"  # Replace with your session API URL
SESSION_ID = "my-session-1238"
API_URL = "https://staging.shortcut.ai"  # Replace with your SpreadJS frontend URL


def create_session_example():
    """Example 1: Create a session without an initial file"""
    response = httpx.post(
        f"{SESSION_API_URL}/sessions",
        json={
            "session_id": SESSION_ID,
            "api_url": API_URL,
            # No init_file_url - we'll upload files later
        },
        timeout=120.0,
    )
    response.raise_for_status()
    print(f"Session created: {response.json()}")


def upload_file_example():
    """Example 2: Upload a local file and get a file:// URL"""
    # Upload your local Excel file
    with open(
        "/Users/feitongyang/Altera/research-infra/shortcut_sdk/examples/assets/empty.xlsx",
        "rb",
    ) as f:
        response = httpx.post(
            f"{SESSION_API_URL}/sessions/{SESSION_ID}/upload_file",
            files={"file": f},
        )
        response.raise_for_status()
        result = response.json()

    print("File uploaded successfully!")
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
            "user_query": "Set cell A1 to 1",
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

    # # Step 3: Use the uploaded file
    # print("\nStep 3: Using uploaded file in query...")
    # user_input_with_uploaded_file_example(file_url)

    print("\nWorkflow complete!")


async def async_upload_example():
    """Example 5: Async file upload with httpx.AsyncClient"""
    async with httpx.AsyncClient() as client:
        # Upload file asynchronously
        with open(
            "/Users/feitongyang/Altera/research-infra/shortcut_sdk/examples/assets/empty.xlsx",
            "rb",
        ) as f:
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

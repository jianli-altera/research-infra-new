# Usage Guide for Shared Links Data

This guide provides recommendations for working with the shared links data.

## Data Access

The data is stored in Google Cloud Storage:
```bash
# List all share links
gsutil ls gs://training-tianhang/shared_link_data/

# Download a specific share link folder
gsutil -m cp -r gs://training-tianhang/shared_link_data/{share-link-uuid}/ ./

# Download all data
gsutil -m cp -r gs://training-tianhang/shared_link_data/ ./shared_link_data/
```

## Quick Start

### Loading a Share Link

```python
import json
from pathlib import Path

DATA_DIR = Path("./shared_link_data")  # After downloading from GCS

def load_share_link(share_id: str):
    """Load all data for a single share link."""
    folder = DATA_DIR / share_id
    
    data = {
        "id": share_id,
        "metadata": None,
        "conversation": None,
        "original_file": None,
    }
    
    # Load metadata
    if (folder / "metadata.json").exists():
        with open(folder / "metadata.json") as f:
            data["metadata"] = json.load(f)
    
    # Load conversation
    if (folder / "conversation_history.txt").exists():
        with open(folder / "conversation_history.txt") as f:
            data["conversation"] = f.read()
    
    # Determine best original file
    for filename in ["original_file.xlsx", "original_state_converted.xlsx", 
                     "original_file_inferred.xlsx", "final_file.xlsx"]:
        path = folder / filename
        if path.exists() and path.stat().st_size > 1000:
            data["original_file"] = path
            break
    
    return data
```

### Iterating Over All Share Links

```python
def iter_share_links():
    """Iterate over all share link folders."""
    for folder in sorted(DATA_DIR.iterdir()):
        if not folder.is_dir():
            continue
        if folder.name.startswith('_') or folder.name.startswith('.'):
            continue
        yield folder.name
```

## Selecting Original Files

### For Training Data (User Input)

Use `original_file.xlsx` when available - this is the user's actual uploaded file:

```python
def get_user_original(share_id: str) -> Path | None:
    """Get the user's originally uploaded file."""
    folder = DATA_DIR / share_id
    
    # Priority: downloaded file > converted file > inferred file
    for filename in ["original_file.xlsx", "original_state_converted.xlsx", 
                     "original_file_inferred.xlsx"]:
        path = folder / filename
        if path.exists() and path.stat().st_size > 1000:
            return path
    return None
```

### For Context (AI Session Start)

Use `original_state_converted.xlsx` - this represents what the AI saw when the session started:

```python
def get_session_start_state(share_id: str) -> Path | None:
    """Get the workbook state at AI session start."""
    folder = DATA_DIR / share_id
    path = folder / "original_state_converted.xlsx"
    if path.exists() and path.stat().st_size > 1000:
        return path
    return None
```

### Understanding the Difference

Many share links started with an empty sheet, then the user uploaded a file during the conversation:

| File | What it represents |
|------|-------------------|
| `original_file.xlsx` | User's uploaded Excel file from storage |
| `original_state_converted.xlsx` | Workbook state when AI session started (may be empty Sheet1) |

Example scenario:
1. User opens Shortcut → gets default empty `Sheet1`
2. User says "analyze my sales data" and uploads `sales_2024.xlsx`
3. AI processes the uploaded file
4. `original_state_converted.xlsx` = empty Sheet1 (session starting state)
5. `original_file.xlsx` = sales_2024.xlsx (the uploaded file)

## Working with Conversations

### Parsing Conversation History

The `conversation_history.txt` file has this format:
```
[USER] 2025-01-15 10:30:00 (attached: file.xlsx)
User message text...

[ASSISTANT:CHAT] 2025-01-15 10:30:15
Assistant response...

[ASSISTANT:CODE_GENERATED] 2025-01-15 10:30:30
async function execute() { ... }
```

```python
import re

def parse_conversation(text: str) -> list[dict]:
    """Parse conversation_history.txt into structured messages."""
    messages = []

    # Pattern: [ROLE:TYPE] timestamp (optional attachments)
    # Use non-capturing groups (?:...) for inner groups to avoid split including them
    header_pattern = r'\[(USER|ASSISTANT:[A-Z_]+)\]\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})?(?:\s*\(attached: ([^)]+)\))?'

    # Split pattern uses non-capturing outer group to get full header as one element
    split_pattern = r'(\[(?:USER|ASSISTANT:[A-Z_]+)\]\s*(?:\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})?(?:\s*\(attached: [^)]+\))?)'
    parts = re.split(split_pattern, text)

    i = 0
    while i < len(parts):
        if parts[i].startswith('['):
            match = re.match(header_pattern, parts[i])
            if match:
                role_type = match.group(1)
                timestamp = match.group(2)
                attachments = match.group(3)

                # Get content (next non-empty part)
                content = parts[i+1].strip() if i+1 < len(parts) else ""

                messages.append({
                    "role": "user" if role_type == "USER" else "assistant",
                    "type": role_type.split(":")[-1].lower() if ":" in role_type else "chat",
                    "timestamp": timestamp,
                    "attachments": attachments.split(", ") if attachments else [],
                    "content": content
                })
                i += 2
                continue
        i += 1

    return messages
```

### Filtering by Message Type

```python
def get_code_blocks(share_id: str) -> list[str]:
    """Extract all generated code from a conversation."""
    folder = DATA_DIR / share_id
    conv_path = folder / "conversation_history.txt"
    
    if not conv_path.exists():
        return []
    
    with open(conv_path) as f:
        text = f.read()
    
    messages = parse_conversation(text)
    return [m["content"] for m in messages if m["type"] == "code_generated"]
```

## Working with Excel Files

### Using openpyxl (with error handling)

```python
from openpyxl import load_workbook
import warnings

warnings.filterwarnings('ignore', category=UserWarning)

def safe_load_workbook(path: Path):
    """Load workbook with error handling for compatibility issues."""
    try:
        return load_workbook(path, data_only=False)
    except Exception as e:
        print(f"Failed to load {path}: {e}")
        return None
```

### Fallback: Direct XML Parsing

For files that fail to load with openpyxl (about 30% have compatibility issues):

```python
import zipfile
from xml.etree import ElementTree as ET

def get_xlsx_info_fallback(path: Path) -> dict:
    """Get basic xlsx info via direct XML parsing."""
    try:
        with zipfile.ZipFile(path, 'r') as zf:
            # Get sheet names
            sheets = []
            workbook_xml = zf.read('xl/workbook.xml')
            root = ET.fromstring(workbook_xml)
            ns = {'main': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            for sheet in root.findall('.//main:sheet', ns):
                sheets.append(sheet.get('name'))
            
            # Count cells
            total_cells = 0
            for name in zf.namelist():
                if name.startswith('xl/worksheets/sheet') and name.endswith('.xml'):
                    sheet_xml = zf.read(name)
                    total_cells += sheet_xml.count(b'<c ')
            
            return {"sheets": sheets, "cell_count": total_cells}
    except Exception as e:
        return {"error": str(e)}
```

## Example: Training Data Pipeline

```python
def prepare_training_example(share_id: str) -> dict | None:
    """Prepare a single training example from a share link."""
    folder = DATA_DIR / share_id
    
    # Skip if no conversation
    conv_path = folder / "conversation_history.txt"
    if not conv_path.exists():
        return None
    
    with open(conv_path) as f:
        conversation = f.read()
    
    if len(conversation.strip()) < 100:  # Too short
        return None
    
    # Get original file
    original_path = get_user_original(share_id)
    if not original_path:
        return None
    
    # Load metadata
    with open(folder / "metadata.json") as f:
        metadata = json.load(f)
    
    return {
        "share_id": share_id,
        "user_id": metadata.get("user_id"),
        "created_at": metadata.get("created_at"),
        "conversation": conversation,
        "original_file_path": str(original_path),
        "original_file_type": original_path.name,
    }
```

## Filtering and Quality Checks

### Check for Minimum Content

```python
def has_sufficient_content(share_id: str, min_cells: int = 10, min_messages: int = 2) -> bool:
    """Check if share link has sufficient content for training."""
    folder = DATA_DIR / share_id
    
    # Check conversation
    conv_path = folder / "conversation_history.txt"
    if conv_path.exists():
        with open(conv_path) as f:
            content = f.read()
        message_count = content.count("[USER]") + content.count("[ASSISTANT:")
        if message_count < min_messages:
            return False
    else:
        return False
    
    # Check original file
    original = get_user_original(share_id)
    if original:
        info = get_xlsx_info_fallback(original)
        if info.get("cell_count", 0) < min_cells:
            return False
    else:
        return False
    
    return True
```

## Batch Processing Example

```python
from concurrent.futures import ProcessPoolExecutor
from tqdm import tqdm

def process_all_share_links():
    """Process all share links with progress tracking."""
    share_ids = list(iter_share_links())
    
    results = []
    for share_id in tqdm(share_ids, desc="Processing"):
        example = prepare_training_example(share_id)
        if example:
            results.append(example)
    
    print(f"Processed {len(share_ids)} share links")
    print(f"Valid training examples: {len(results)}")
    return results
```

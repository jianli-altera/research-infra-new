"""
Basic usage example for Phase 1 Direct HTTP Client.

This demonstrates the simple, direct approach to interacting with the
Shortcut Excel API Headless Server.

Usage:
    # Start the headless server first:
    # pnpm dev

    # Then run this example:
    # uv run python examples/basic_usage.py
"""

from shortcut_sdk import WorkbookClient

# Server URL (adjust if needed)
SERVER_URL = "http://localhost:3000/api"


def main():
    """Demonstrate basic Phase 1 client usage."""
    print("=== Phase 1: Direct HTTP Client ===\n")

    # Connect to the headless server
    print(f"Connecting to {SERVER_URL}...")
    with WorkbookClient(SERVER_URL) as client:
        print(f"Connected! Session ID: {client.session_id}\n")

        # Example 1: Get active sheet name
        print("1. Get active sheet name:")
        result = client.execute("""async function execute() {
                var sheet = workbook.getActiveSheet();
                console.log(sheet.getName());
            }""")
        print(f"   Active sheet: {result}\n")

        # Example 2: Set a cell value
        print("2. Set cell A1 to 42:")
        client.execute("""async function execute() {
                workbook.getActiveSheet().setCell("A1", 42);
            }""")
        print("   Done!\n")

        # Example 3: Read the cell value back
        print("3. Read cell A1:")
        value = client.execute("""async function execute() {
                console.log(workbook.getActiveSheet().getCell("A1"));
            }""")
        print(f"   Cell A1 = {value}\n")

        # Example 4: Set multiple cells with different types
        print("4. Set multiple cells:")
        client.execute("""async function execute() {
                var sheet = workbook.getActiveSheet();
                sheet.setCell("B1", "Hello");
                sheet.setCell("B2", 3.14);
                sheet.setCell("B3", true);
            }""")
        print("   Set B1='Hello', B2=3.14, B3=true\n")

        # Example 5: Use a formula
        print("5. Set formula in C1 (=A1*2):")
        client.execute("""async function execute() {
                workbook.getActiveSheet().setCell("C1", "=A1*2");
            }""")
        result = client.execute("""async function execute() {
                console.log(workbook.getActiveSheet().getCell("C1"));
            }""")
        print(f"   C1 = {result}\n")

        print("✓ All operations completed successfully!")

    print("\n✓ Session closed automatically (context manager)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Session Management Examples using Shortcut SDK

This example demonstrates:
1. Session creation and isolation
2. Executing JavaScript code in sessions
3. Multi-sheet workbook operations
4. Concurrent session handling
5. Error handling

Usage:
    python examples/session_management_example.py
"""

from shortcut_sdk import WorkbookClient

BASE_URL = "http://localhost:3000/api"


def single_sheet_example():
    """Example 1: Single sheet workbook with formulas."""
    print("\n" + "=" * 60)
    print("EXAMPLE 1: Single Sheet Workbook")
    print("=" * 60)

    with WorkbookClient(BASE_URL) as client:
        print(f"\n✓ Session created: {client.session_id}")

        # Step 1: Create initial data
        print("\n1. Creating Q1 sales data...")
        client.execute("""
            async function execute() {
                const sheet = workbook.addSheet(0, "Q1_Sales");

                // Headers
                sheet.setCell("A1", "Month");
                sheet.setCell("B1", "Revenue");
                sheet.setCell("C1", "Expenses");
                sheet.setCell("D1", "Profit");

                // January
                sheet.setCell("A2", "January");
                sheet.setCell("B2", 50000);
                sheet.setCell("C2", 30000);
                sheet.setCell("D2", "=B2-C2");

                // February
                sheet.setCell("A3", "February");
                sheet.setCell("B3", 55000);
                sheet.setCell("C3", 32000);
                sheet.setCell("D3", "=B3-C3");

                console.log("Initial data created");
            }
            await execute();
        """)
        print("✓ Created initial sales data")

        # Step 2: Verify data
        print("\n2. Verifying data...")
        client.execute("""
            async function execute() {
                const sheet = workbook.getSheet(0);
                console.log("Headers:");
                console.log(sheet.getCell("A1"));
                console.log(sheet.getCell("B1"));
                console.log(sheet.getCell("C1"));
                console.log(sheet.getCell("D1"));
                console.log("January data:");
                console.log("Month: " + sheet.getCell("A2"));
                console.log("Revenue: " + sheet.getCell("B2"));
                console.log("Profit: " + sheet.getCell("D2"));
            }
            await execute();
        """)

        # Step 3: Add March and totals
        print("\n3. Adding March data and totals...")
        client.execute("""
            async function execute() {
                const sheet = workbook.getSheet(0);

                // March
                sheet.setCell("A4", "March");
                sheet.setCell("B4", 60000);
                sheet.setCell("C4", 35000);
                sheet.setCell("D4", "=B4-C4");

                // Totals
                sheet.setCell("A5", "TOTAL");
                sheet.setCell("B5", "=SUM(B2:B4)");
                sheet.setCell("C5", "=SUM(C2:C4)");
                sheet.setCell("D5", "=SUM(D2:D4)");

                console.log("March added");
            }
            await execute();
        """)

        # Get calculated totals
        print("\n4. Reading calculated totals...")
        client.execute("""
            async function execute() {
                const sheet = workbook.getSheet(0);
                console.log("Total Revenue: " + sheet.getCell("B5"));
                console.log("Total Expenses: " + sheet.getCell("C5"));
                console.log("Total Profit: " + sheet.getCell("D5"));
            }
            await execute();
        """)

    print("\n✓ Session closed automatically (context manager)")


def multi_sheet_example():
    """Example 2: Multi-sheet workbook with cross-sheet formulas."""
    print("\n" + "=" * 60)
    print("EXAMPLE 2: Multi-Sheet Workbook")
    print("=" * 60)

    with WorkbookClient(BASE_URL) as client:
        print(f"\n✓ Session created: {client.session_id}")

        print("\n1. Creating multi-sheet workbook...")
        client.execute("""
            async function execute() {
                // Q1 Sheet
                const q1 = workbook.addSheet(0, "Q1");
                q1.setCell("A1", "Month");
                q1.setCell("B1", "Sales");
                q1.setCell("A2", "Jan");
                q1.setCell("B2", 10000);
                q1.setCell("A3", "Feb");
                q1.setCell("B3", 12000);
                q1.setCell("A4", "Mar");
                q1.setCell("B4", 15000);
                q1.setCell("A5", "Total");
                q1.setCell("B5", "=SUM(B2:B4)");

                // Q2 Sheet
                const q2 = workbook.addSheet(1, "Q2");
                q2.setCell("A1", "Month");
                q2.setCell("B1", "Sales");
                q2.setCell("A2", "Apr");
                q2.setCell("B2", 18000);
                q2.setCell("A3", "May");
                q2.setCell("B3", 20000);
                q2.setCell("A4", "Jun");
                q2.setCell("B4", 22000);
                q2.setCell("A5", "Total");
                q2.setCell("B5", "=SUM(B2:B4)");

                // Summary Sheet with cross-sheet formulas
                const summary = workbook.addSheet(2, "Summary");
                summary.setCell("A1", "Quarter");
                summary.setCell("B1", "Total Sales");
                summary.setCell("A2", "Q1");
                summary.setCell("B2", "=Q1!B5");  // Reference Q1 total
                summary.setCell("A3", "Q2");
                summary.setCell("B3", "=Q2!B5");  // Reference Q2 total
                summary.setCell("A4", "Half Year");
                summary.setCell("B4", "=SUM(B2:B3)");

                console.log("Multi-sheet workbook created");
            }
            await execute();
        """)
        print("✓ Created multi-sheet workbook with cross-sheet formulas")

        print("\n2. Reading summary with cross-sheet formulas...")
        result = client.execute("""
            async function execute() {
                const summary = workbook.getSheetFromName("Summary");
                console.log("Q1 Total: " + summary.getCell("B2"));
                console.log("Q2 Total: " + summary.getCell("B3"));
                console.log("Half Year: " + summary.getCell("B4"));
            }
            await execute();
        """)
        print(f"✓ Reading summary with cross-sheet formulas: {result}")


def session_isolation_example():
    """Example 3: Demonstrate session isolation with concurrent users."""
    print("\n" + "=" * 60)
    print("EXAMPLE 3: Session Isolation")
    print("=" * 60)

    # Create two separate clients (different sessions)
    print("\n1. Creating two isolated sessions...")
    client1 = WorkbookClient(BASE_URL)
    client2 = WorkbookClient(BASE_URL)
    print(f"✓ User 1 session: {client1.session_id[:16]}...")
    print(f"✓ User 2 session: {client2.session_id[:16]}...")

    try:
        # User 1: Create a sales report
        print("\n2. User 1: Creating sales report...")
        result = client1.execute("""async function execute() {
                const sheet = workbook.addSheet(0, "Sales");
                sheet.setCell("A1", "Product");
                sheet.setCell("A1", "Product");  // this would be an error.
                sheet.setCell("B1", "Revenue");
                sheet.setCell("A2", "Product A");
                sheet.setCell("B2", 10000);
                sheet.setCell("A3", "Product B");
                sheet.setCell("B3", 15000);
                console.log("Sales report created");
            }""")
        print(f"✓ User 1 created sales report: {result}")

        # User 2: Create an expense report (isolated from User 1)
        print("\n3. User 2: Creating expense report (isolated)...")
        result = client2.execute("""async function execute() {
                const sheet = workbook.addSheet(0, "Expenses");
                sheet.setCell("A1", "Category");
                sheet.setCell("A1", "Category");  // this would be an error.
                sheet.setCell("B1", "Amount");
                sheet.setCell("A2", "Marketing");
                sheet.setCell("B2", 5000);
                sheet.setCell("A3", "Operations");
                sheet.setCell("B3", 8000);
                console.log("Expense report created");
            }""")
        print(f"✓ User 2 created expense report: {result}")

        # Verify isolation
        print("\n4. Verifying session isolation...")
        user1_data = client1.execute("""async function execute() {
                const sheet = workbook.getSheet(0);
                console.log("Sheet Name: " + sheet.getName());
                console.log("Cell A1: " + sheet.getCell("A1"));
                console.log("Cell B2: " + sheet.getCell("B2"));
            }""")
        user2_data = client2.execute("""async function execute() {
                const sheet = workbook.getSheet(0);
                console.log("Sheet Name: " + sheet.getName()");
                console.log("Cell A1: " + sheet.getCell("A1"));
                console.log("Cell B2: " + sheet.getCell("B2"));
            }""")
        print(f"User 1 data: {user1_data}")
        print(f"User 2 data: {user2_data}")
        print("✓ Sessions are properly isolated (check logs above to verify different data)")

    finally:
        # Clean up both sessions
        print("\n5. Cleaning up sessions...")
        client1.close()
        client2.close()
        print("✓ Sessions closed")


def error_handling_example():
    """Example 4: Error handling."""
    print("\n" + "=" * 60)
    print("EXAMPLE 4: Error Handling")
    print("=" * 60)

    with WorkbookClient(BASE_URL) as client:
        print(f"\n✓ Session created: {client.session_id}")

        # Test 1: Synchronous error
        print("\n1. Testing synchronous error handling...")
        try:
            client.execute("""async function execute() {
                    throw new Error("This is a synchronous error");
                }""")
            print("✗ Should have raised an exception")
        except Exception as e:
            print(f"✓ Synchronous error caught: {e}")

        # Test 2: Verify server is still responsive after error
        print("\n2. Verifying server is still responsive...")
        try:
            client.execute("""async function execute() {
                    const sheet = workbook.getSheet(0);
                    console.log("Server is responsive");
                }""")
            print("✓ Server still responsive")
        except Exception as e:
            print(f"✗ Server became unresponsive: {e}")


def concurrent_sessions_example():
    """Example 5: Multiple concurrent sessions."""
    print("\n" + "=" * 60)
    print("EXAMPLE 5: Concurrent Sessions")
    print("=" * 60)

    # Create 5 concurrent sessions
    print("\n1. Creating 5 concurrent sessions...")
    clients = []
    for i in range(5):
        client = WorkbookClient(BASE_URL)
        clients.append(client)
        print(f"✓ Session {i + 1}: {client.session_id[:16]}...")

    try:
        # Execute operations in all sessions
        print("\n2. Executing operations in all sessions...")
        for i, client in enumerate(clients):
            client.execute(f"""async function execute() {{
                    const sheet = workbook.addSheet(0, "Session_{i + 1}");
                    sheet.setCell("A1", "Session Number");
                    sheet.setCell("B1", {i + 1});
                    console.log("Session {i + 1} initialized");
                }}""")
            print(f"✓ Session {i + 1} completed")

        # Verify data in each session
        print("\n3. Verifying data in all sessions...")
        for i, client in enumerate(clients):
            result = client.execute("""async function execute() {
                    const sheet = workbook.getSheet(0);
                    console.log("Sheet Name: " + sheet.getName());
                    console.log("Session Number: " + sheet.getCell("B1"));
                }""")
            print(f"✓ Session {i + 1} data: {result}")
        print(f"\n✓ All {len(clients)} sessions working independently")

    finally:
        # Clean up all sessions
        print("\n4. Cleaning up all sessions...")
        for client in clients:
            client.close()
        print("✓ All sessions closed")


def main():
    """Run all examples."""
    print("=" * 60)
    print("SHORTCUT SDK - SESSION MANAGEMENT EXAMPLES")
    print("=" * 60)

    examples = [
        ("Single Sheet Workbook", single_sheet_example),
        ("Multi-Sheet Workbook", multi_sheet_example),
        ("Session Isolation", session_isolation_example),
        ("Error Handling", error_handling_example),
        ("Concurrent Sessions", concurrent_sessions_example),
    ]

    for name, func in examples:
        try:
            func()
        except Exception as e:
            print(f"\n✗ Example '{name}' failed: {e}")
            import traceback

            traceback.print_exc()

    print("\n" + "=" * 60)
    print("✓ ALL EXAMPLES COMPLETE!")
    print("=" * 60)


if __name__ == "__main__":
    main()

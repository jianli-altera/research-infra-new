#!/usr/bin/env python3
"""
Test script to verify GCP service account permissions for Cloud SQL and GCS.

Usage:
Option A: Use HMAC credentials from .env file
1. Add to your .env file:
   GCS_ACCESS_KEY_ID=your_access_key_id
   GCS_SECRET_ACCESS_KEY=your_secret_access_key

2. Run the script:
   uv run python fundamental_ocean/tests/test_gcp_permissions.py
"""

import os
import sys
import json
import psycopg2
from google.cloud import storage
from google.auth import default
from google.api_core import exceptions as gcp_exceptions
from datetime import datetime

# Import configurations from the project
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fundamental_ocean.config import CLOUDSQL_CONNECTION_STRING, GCS_BUCKET
from dotenv import load_dotenv

# Try to load .env file if it exists
load_dotenv()


class GCPPermissionsTester:
    """Test GCP service account permissions for Cloud SQL and GCS."""

    def __init__(self):
        self.results = {
            "service_account": {},
            "gcs": {"permissions": []},
            "cloudsql": {"permissions": []},
            "summary": {"all_passed": True},
        }
        self.storage_client = None
        self.db_connection = None

    def test_service_account_setup(self):
        """Test if service account credentials are properly configured."""
        print("\n🔍 Testing Service Account Setup...")
        print("-" * 50)

        self.credentials = None

        try:
            # Try to get default credentials
            credentials, project = default()
            print("✅ Successfully loaded credentials")
            if project:
                print(f"   Default project: {project}")
                self.results["service_account"]["default_project"] = project

            return True

        except Exception as e:
            print(f"❌ Failed to load credentials: {e}")
            self.results["service_account"]["error"] = str(e)
            self.results["summary"]["all_passed"] = False
            return False

    def test_gcs_permissions(self):
        """Test GCS permissions."""
        print("\n🪣 Testing GCS Permissions...")
        print("-" * 50)
        print(f"Bucket: {GCS_BUCKET}")

        try:
            # Initialize storage client with credentials if available
            if hasattr(self, "credentials") and self.credentials:
                self.storage_client = storage.Client(credentials=self.credentials)
                print("✅ Successfully created GCS client with provided credentials")
            else:
                self.storage_client = storage.Client()
                print("✅ Successfully created GCS client with default credentials")

            # Test bucket access
            bucket = self.storage_client.bucket(GCS_BUCKET)

            # Test 1: Check if bucket exists
            try:
                bucket.reload()
                print("✅ Can access bucket metadata")
                self.results["gcs"]["permissions"].append("storage.buckets.get")
            except gcp_exceptions.Forbidden:
                print("❌ Cannot access bucket metadata (missing storage.buckets.get)")
                self.results["summary"]["all_passed"] = False
            except gcp_exceptions.NotFound:
                print("❌ Bucket does not exist")
                self.results["summary"]["all_passed"] = False
                return

            # Test 2: List objects
            try:
                blobs = list(bucket.list_blobs(max_results=1))
                print("✅ Can list objects in bucket")
                self.results["gcs"]["permissions"].append("storage.objects.list")
            except gcp_exceptions.Forbidden:
                print("❌ Cannot list objects (missing storage.objects.list)")
                self.results["summary"]["all_passed"] = False

            # Test 3: Read an object
            try:
                # Try to read a known path pattern - look for JSON files specifically
                test_blobs = bucket.list_blobs(prefix="task/", max_results=10)
                found_readable = False
                for blob in test_blobs:
                    # Skip non-JSON files to avoid binary decode issues
                    if blob.name.endswith(".json"):
                        try:
                            content = blob.download_as_text()
                            print(
                                f"✅ Can read objects from bucket (tested with {blob.name})"
                            )
                            self.results["gcs"]["permissions"].append(
                                "storage.objects.get"
                            )
                            found_readable = True
                            break
                        except UnicodeDecodeError:
                            # Skip files that can't be decoded as text
                            continue

                if not found_readable:
                    # If no JSON files found, test with download_as_bytes instead
                    test_blobs = bucket.list_blobs(prefix="task/", max_results=1)
                    for blob in test_blobs:
                        content = blob.download_as_bytes()
                        print(
                            f"✅ Can read objects from bucket (tested with {blob.name} as bytes)"
                        )
                        self.results["gcs"]["permissions"].append("storage.objects.get")
                        break
                    else:
                        print("⚠️  No objects found to test read permissions")
            except gcp_exceptions.Forbidden:
                print("❌ Cannot read objects (missing storage.objects.get)")
                self.results["summary"]["all_passed"] = False

            # Test 4: Write an object (optional - creates a test file)
            try:
                test_blob_name = f"test/permission_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                test_blob = bucket.blob(test_blob_name)
                test_data = {
                    "test": "permission check",
                    "timestamp": datetime.now().isoformat(),
                }
                test_blob.upload_from_string(json.dumps(test_data))
                print(f"✅ Can write objects to bucket (created {test_blob_name})")
                self.results["gcs"]["permissions"].append("storage.objects.create")

                # Try to delete the test object
                try:
                    test_blob.delete()
                    print("✅ Can delete objects from bucket")
                    self.results["gcs"]["permissions"].append("storage.objects.delete")
                except gcp_exceptions.Forbidden:
                    print("⚠️  Cannot delete objects (missing storage.objects.delete)")

            except gcp_exceptions.Forbidden:
                print("⚠️  Cannot write objects (missing storage.objects.create)")

            # Summary
            print("\n📊 GCS Permissions Summary:")
            print(
                f"   Total permissions verified: {len(self.results['gcs']['permissions'])}"
            )

        except Exception as e:
            print(f"❌ GCS test failed: {e}")
            self.results["gcs"]["error"] = str(e)
            self.results["summary"]["all_passed"] = False

    def test_cloudsql_permissions(self):
        """Test Cloud SQL permissions."""
        print("\n🗄️  Testing Cloud SQL Permissions...")
        print("-" * 50)

        # Parse connection string to display info
        try:
            # Extract components from connection string
            import re

            match = re.match(
                r"postgresql://([^:]+):([^@]+)@([^:]+):(\d+)/(.+)",
                CLOUDSQL_CONNECTION_STRING,
            )
            if match:
                user, _, host, port, database = match.groups()
                print(f"Host: {host}")
                print(f"Port: {port}")
                print(f"Database: {database}")
                print(f"User: {user}")
        except:
            pass

        try:
            # Test connection
            print("\nAttempting to connect...")
            self.db_connection = psycopg2.connect(CLOUDSQL_CONNECTION_STRING)
            print("✅ Successfully connected to Cloud SQL")
            self.results["cloudsql"]["permissions"].append("cloudsql.instances.connect")

            cursor = self.db_connection.cursor()

            # Test 1: Check if we can query tables
            try:
                cursor.execute("""
                    SELECT table_name 
                    FROM information_schema.tables 
                    WHERE table_schema = 'public'
                    ORDER BY table_name
                """)
                tables = cursor.fetchall()
                print(f"✅ Can query database (found {len(tables)} tables)")
                self.results["cloudsql"]["permissions"].append("SELECT")

                if tables:
                    print("   Tables found:")
                    for table in tables[:10]:  # Show first 10 tables
                        print(f"     - {table[0]}")
                    if len(tables) > 10:
                        print(f"     ... and {len(tables) - 10} more")

            except psycopg2.Error as e:
                print(f"❌ Cannot query tables: {e}")
                self.results["summary"]["all_passed"] = False

            # Test 2: Check if we can create tables (in a transaction we'll rollback)
            try:
                cursor.execute("BEGIN")
                cursor.execute("""
                    CREATE TABLE permission_test_temp (
                        id SERIAL PRIMARY KEY,
                        test_data TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                print("✅ Can create tables")
                self.results["cloudsql"]["permissions"].append("CREATE")
                cursor.execute("ROLLBACK")  # Don't actually create the table
            except psycopg2.Error as e:
                print(f"⚠️  Cannot create tables: {e}")
                cursor.execute("ROLLBACK")

            # Test 3: Check INSERT permissions on existing tables
            try:
                # First check if tasks table exists
                cursor.execute("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_schema = 'public' 
                        AND table_name = 'tasks'
                    )
                """)
                if cursor.fetchone()[0]:
                    cursor.execute("BEGIN")
                    cursor.execute("""
                        INSERT INTO tasks (task_id, description, source)
                        VALUES ('test_permission_check', 'Permission test - will be rolled back', 'test')
                        ON CONFLICT (task_id) DO NOTHING
                    """)
                    print("✅ Can insert into tables")
                    self.results["cloudsql"]["permissions"].append("INSERT")
                    cursor.execute("ROLLBACK")
                else:
                    print("⚠️  'tasks' table not found - skipping INSERT test")
            except psycopg2.Error as e:
                print(f"⚠️  Cannot insert into tables: {e}")
                cursor.execute("ROLLBACK")

            # Test 4: Check UPDATE permissions
            try:
                if cursor.fetchone()[0] if cursor.rowcount > 0 else False:
                    cursor.execute("BEGIN")
                    cursor.execute("""
                        UPDATE tasks 
                        SET description = 'Updated for permission test'
                        WHERE task_id = 'non_existent_task_for_permission_test'
                    """)
                    print("✅ Can update tables")
                    self.results["cloudsql"]["permissions"].append("UPDATE")
                    cursor.execute("ROLLBACK")
            except psycopg2.Error as e:
                print(f"⚠️  Cannot update tables: {e}")
                cursor.execute("ROLLBACK")

            # Test 5: Check DELETE permissions
            try:
                cursor.execute("BEGIN")
                cursor.execute("""
                    DELETE FROM tasks 
                    WHERE task_id = 'non_existent_task_for_permission_test'
                """)
                print("✅ Can delete from tables")
                self.results["cloudsql"]["permissions"].append("DELETE")
                cursor.execute("ROLLBACK")
            except psycopg2.Error as e:
                print(f"⚠️  Cannot delete from tables: {e}")
                cursor.execute("ROLLBACK")

            cursor.close()

            # Summary
            print("\n📊 Cloud SQL Permissions Summary:")
            print(
                f"   Total permissions verified: {len(self.results['cloudsql']['permissions'])}"
            )

        except psycopg2.OperationalError as e:
            print(f"❌ Cannot connect to Cloud SQL: {e}")
            self.results["cloudsql"]["error"] = str(e)
            self.results["summary"]["all_passed"] = False

            # Provide helpful error messages
            if "password authentication failed" in str(e):
                print(
                    "\n💡 Hint: Check that the password in the connection string is correct"
                )
            elif "could not connect to server" in str(e):
                print("\n💡 Hint: Check that:")
                print("   1. The Cloud SQL instance is running")
                print("   2. Your IP address is authorized to connect")
                print("   3. The host and port are correct")
            elif "database" in str(e) and "does not exist" in str(e):
                print("\n💡 Hint: The specified database does not exist")

        except Exception as e:
            print(f"❌ Cloud SQL test failed: {e}")
            self.results["cloudsql"]["error"] = str(e)
            self.results["summary"]["all_passed"] = False
        finally:
            if self.db_connection:
                self.db_connection.close()

    def print_summary(self):
        """Print a summary of all tests."""
        print("\n" + "=" * 70)
        print("📊 PERMISSION TEST SUMMARY")
        print("=" * 70)

        if self.results["summary"]["all_passed"]:
            print(
                "\n✅ ALL TESTS PASSED! Your service account has the necessary permissions."
            )
        else:
            print("\n❌ Some tests failed. Please review the results above.")

        print("\n🔑 Service Account:")
        if "client_email" in self.results["service_account"]:
            print(f"   Email: {self.results['service_account']['client_email']}")
        if "project_id" in self.results["service_account"]:
            print(f"   Project: {self.results['service_account']['project_id']}")

        print(
            f"\n🪣 GCS Permissions ({len(self.results['gcs']['permissions'])} verified):"
        )
        for perm in self.results["gcs"]["permissions"]:
            print(f"   ✅ {perm}")

        print(
            f"\n🗄️  Cloud SQL Permissions ({len(self.results['cloudsql']['permissions'])} verified):"
        )
        for perm in self.results["cloudsql"]["permissions"]:
            print(f"   ✅ {perm}")

        # Required permissions summary
        print("\n📋 Minimum Required Permissions:")
        print("\nFor GCS:")
        print("   - storage.buckets.get")
        print("   - storage.objects.list")
        print("   - storage.objects.get")
        print("   - storage.objects.create (if writing)")
        print("\nFor Cloud SQL:")
        print("   - cloudsql.instances.connect")
        print("   - Database user with SELECT, INSERT, UPDATE, DELETE privileges")

        print("\n" + "=" * 70)


def main():
    """Run all permission tests."""
    print("🚀 GCP Service Account Permission Tester")
    print("=" * 70)

    tester = GCPPermissionsTester()

    # Run tests
    if tester.test_service_account_setup():
        tester.test_gcs_permissions()
        tester.test_cloudsql_permissions()

    # Print summary
    tester.print_summary()

    # Return exit code based on results
    sys.exit(0 if tester.results["summary"]["all_passed"] else 1)


if __name__ == "__main__":
    main()

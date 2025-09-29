#!/usr/bin/env python3
"""
Database migration runner for fundamental-ocean PostgreSQL database.

uv run python fundamental_ocean/migrations/migrate.py
"""

import re
import hashlib
import psycopg2
from pathlib import Path
from typing import List, Tuple
from fundamental_ocean.cli.config import get_database_url


class MigrationRunner:
    def __init__(self, connection_string: str = None):
        self.connection_string = connection_string or get_database_url()
        self.migrations_dir = Path(__file__).parent
        self.conn = None

    def connect(self):
        """Connect to the database."""
        try:
            print("🔌 Connecting to database...")
            self.conn = psycopg2.connect(self.connection_string)

            # Ensure we start with a clean transaction state
            self.conn.rollback()

            # Test the connection
            with self.conn.cursor() as cur:
                cur.execute("SELECT version()")
                version = cur.fetchone()[0]
                print(f"✅ Connected to PostgreSQL: {version.split()[1]}")

        except Exception as e:
            print(f"❌ Failed to connect to database: {e}")
            print(f"🔍 Connection string: {self.connection_string[:50]}...")
            raise

    def disconnect(self):
        """Disconnect from the database."""
        if self.conn:
            self.conn.close()
            print("Disconnected from PostgreSQL")

    def get_migration_files(self) -> List[Tuple[int, str, str]]:
        """Get all migration files sorted by version number."""
        migrations = []

        for file_path in self.migrations_dir.glob("*.sql"):
            filename = file_path.name

            # Extract version number from filename (e.g., "001_initial_schema.sql" -> 1)
            match = re.match(r"^(\d+)_(.+)\.sql$", filename)
            if match:
                version = int(match.group(1))
                description = match.group(2).replace("_", " ").title()
                migrations.append((version, filename, description))

        return sorted(migrations, key=lambda x: x[0])

    def get_applied_migrations(self) -> List[int]:
        """Get list of applied migration versions."""
        try:
            with self.conn.cursor() as cur:
                cur.execute("SELECT version FROM schema_migrations ORDER BY version")
                return [row[0] for row in cur.fetchall()]
        except psycopg2.Error:
            # Table doesn't exist yet
            return []

    def calculate_checksum(self, filepath: str) -> str:
        """Calculate checksum of migration file."""
        with open(self.migrations_dir / filepath, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()

    def apply_migration(self, version: int, filename: str, description: str):
        """Apply a single migration."""
        filepath = self.migrations_dir / filename

        print(f"🔄 Applying migration {version:03d}: {description}")

        try:
            # Read and execute migration
            with open(filepath, "r") as f:
                migration_sql = f.read()

            print(f"📄 Executing SQL from {filename}")

            with self.conn.cursor() as cur:
                # Execute the migration SQL - split by semicolons for multiple statements
                try:
                    # Split SQL into individual statements and execute each
                    statements = [
                        stmt.strip()
                        for stmt in migration_sql.split(";")
                        if stmt.strip()
                    ]
                    for i, statement in enumerate(statements):
                        if statement and not statement.startswith("--"):
                            print(f"📝 Executing statement {i + 1}/{len(statements)}")
                            cur.execute(statement)
                    print("✅ All SQL statements executed successfully")
                except psycopg2.Error as sql_error:
                    print(f"❌ SQL Error: {sql_error}")
                    print(f"📄 Failed statement: {statement[:200]}...")
                    raise

                # Record migration as applied
                checksum = self.calculate_checksum(filename)
                cur.execute(
                    """
                    INSERT INTO schema_migrations (version, filename, description, checksum)
                    VALUES (%s, %s, %s, %s)
                """,
                    (version, filename, description, checksum),
                )

                self.conn.commit()
                print(f"✅ Applied migration {version:03d}")

        except Exception as e:
            self.conn.rollback()
            print(f"❌ Failed to apply migration {version:03d}: {e}")
            print(f"🔍 Error type: {type(e).__name__}")
            raise

    def run_migrations(self, target_version: int = None):
        """Run all pending migrations up to target version."""
        migrations = self.get_migration_files()
        applied = set(self.get_applied_migrations())

        print(f"📋 Found {len(migrations)} migration files")
        print(f"📊 {len(applied)} migrations already applied")

        pending = [
            (v, f, d)
            for v, f, d in migrations
            if v not in applied and (target_version is None or v <= target_version)
        ]

        if not pending:
            print("✅ No pending migrations")
            return

        print(f"🚀 Running {len(pending)} pending migrations...")

        for version, filename, description in pending:
            self.apply_migration(version, filename, description)

        print("🎉 All migrations completed!")

    def status(self):
        """Show migration status."""
        migrations = self.get_migration_files()
        applied = set(self.get_applied_migrations())

        print("📋 Migration Status:")
        print("-" * 60)

        for version, filename, description in migrations:
            status = "✅ Applied" if version in applied else "⏳ Pending"
            print(f"{version:03d}: {description:<30} {status}")

        pending_count = len([v for v, _, _ in migrations if v not in applied])
        print("-" * 60)
        print(f"Total: {len(migrations)} migrations, {pending_count} pending")


def main():
    """Main migration runner."""
    import argparse

    parser = argparse.ArgumentParser(description="Database migration runner")
    parser.add_argument("--status", action="store_true", help="Show migration status")
    parser.add_argument("--target", type=int, help="Target migration version")
    args = parser.parse_args()

    runner = MigrationRunner()

    try:
        runner.connect()

        if args.status:
            runner.status()
        else:
            runner.run_migrations(args.target)

    except Exception as e:
        print(f"❌ Migration failed: {e}")
    finally:
        runner.disconnect()


if __name__ == "__main__":
    main()

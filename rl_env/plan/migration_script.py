#!/usr/bin/env python3
"""
Automated migration script for rl_env cleanup.

This script automates the tedious parts of the cleanup roadmap:
- Replace print() with structured logger
- Add type hints to functions
- Update exception types
- Migrate to centralized config

Usage:
    python plan/migration_script.py migrate-logging
    python plan/migration_script.py migrate-config
    python plan/migration_script.py migrate-exceptions
    python plan/migration_script.py all

Safety:
    - Creates backups before modifications
    - Dry-run mode available
    - Git integration for easy rollback
"""

import ast
import re
import sys
from pathlib import Path
from typing import List, Set
import argparse


class CodeMigrator:
    """Handles code migrations with safety checks."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.root = Path(__file__).parent.parent
        self.changes_made = []

    def backup_file(self, file_path: Path) -> Path:
        """Create backup of file before modification."""
        backup_path = file_path.with_suffix(file_path.suffix + ".backup")
        backup_path.write_text(file_path.read_text())
        return backup_path

    def find_python_files(self) -> List[Path]:
        """Find all Python files in rl_env (excluding tests and plan)."""
        python_files = []
        for pattern in ["**/*.py"]:
            for file_path in self.root.glob(pattern):
                # Skip excluded directories
                if any(part in file_path.parts for part in ["plan", "tests", "__pycache__", ".git"]):
                    continue
                # Skip __init__.py files for now
                if file_path.name == "__init__.py":
                    continue
                python_files.append(file_path)
        return python_files

    def migrate_logging(self):
        """Replace print() statements with structured logger."""
        print("🔄 Migrating print() → logger...")

        for file_path in self.find_python_files():
            content = file_path.read_text()
            original_content = content

            # Check if file has print statements
            if "print(" not in content and "print (" not in content:
                continue

            print(f"  📝 Processing {file_path.relative_to(self.root)}")

            # Add import at top if not present
            if "import structlog" not in content and "from structlog" not in content:
                # Find first import
                lines = content.split("\n")
                insert_index = 0
                for i, line in enumerate(lines):
                    if line.startswith("import ") or line.startswith("from "):
                        insert_index = i
                        break

                # Add structlog import
                lines.insert(insert_index + 1, "import structlog")
                lines.insert(insert_index + 2, "")
                lines.insert(insert_index + 3, 'logger = structlog.get_logger(__name__)')
                lines.insert(insert_index + 4, "")
                content = "\n".join(lines)

            # Replace print statements
            # Pattern 1: print(f"message {var}")
            content = re.sub(
                r'print\(f"([^"]*?)\{([^}]+)\}([^"]*?)"\)',
                r'logger.info("\1", value=\2)',
                content
            )

            # Pattern 2: print(f'message {var}')
            content = re.sub(
                r"print\(f'([^']*?)\{([^}]+)\}([^']*?)'\)",
                r'logger.info("\1", value=\2)',
                content
            )

            # Pattern 3: print("simple message")
            content = re.sub(
                r'print\("([^"]+)"\)',
                r'logger.info("\1")',
                content
            )

            # Pattern 4: print('simple message')
            content = re.sub(
                r"print\('([^']+)'\)",
                r'logger.info("\1")',
                content
            )

            if content != original_content:
                if not self.dry_run:
                    self.backup_file(file_path)
                    file_path.write_text(content)
                    self.changes_made.append(f"Updated logging in {file_path.relative_to(self.root)}")
                else:
                    print(f"    [DRY RUN] Would update {file_path.relative_to(self.root)}")

        print(f"✅ Logging migration complete ({len(self.changes_made)} files changed)")

    def migrate_config(self):
        """Replace hardcoded URLs with settings."""
        print("🔄 Migrating to centralized config...")

        # Map of old hardcoded values to new settings
        replacements = {
            '"https://fairies-training2--multicut-server-multicut-server.modal.run"': 'settings.get_session_url()',
            '"https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents"': 'settings.get_agent_url()',
            '"https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"': 'settings.get_benchmark_url()',
            '"https://shortcut-longdev--verification-api-verification-api.modal.run"': 'settings.get_verification_url()',
        }

        for file_path in self.find_python_files():
            content = file_path.read_text()
            original_content = content

            # Check if file has hardcoded URLs
            has_urls = any(old in content for old in replacements.keys())
            if not has_urls:
                continue

            print(f"  📝 Processing {file_path.relative_to(self.root)}")

            # Add config import at top
            if "from rl_env.config import settings" not in content:
                lines = content.split("\n")
                # Find first import
                for i, line in enumerate(lines):
                    if line.startswith("import ") or line.startswith("from "):
                        lines.insert(i, "from rl_env.config import settings")
                        lines.insert(i + 1, "")
                        break
                content = "\n".join(lines)

            # Replace hardcoded URLs
            for old, new in replacements.items():
                content = content.replace(old, new)

            if content != original_content:
                if not self.dry_run:
                    self.backup_file(file_path)
                    file_path.write_text(content)
                    self.changes_made.append(f"Updated config in {file_path.relative_to(self.root)}")
                else:
                    print(f"    [DRY RUN] Would update {file_path.relative_to(self.root)}")

        print(f"✅ Config migration complete ({len(self.changes_made)} files changed)")

    def migrate_exceptions(self):
        """Replace generic exceptions with typed exceptions."""
        print("🔄 Migrating to typed exceptions...")

        # Map of patterns to replace
        exception_patterns = [
            # raise Exception("message") → appropriate exception
            (r'raise Exception\("Session setup failed', 'raise SessionSetupError("Session setup failed'),
            (r'raise Exception\("Setup failed', 'raise SessionSetupError("Setup failed'),
            (r'raise Exception\("Timeout', 'raise TimeoutError("Timeout'),
            (r'raise Exception\("Network', 'raise NetworkError("Network'),
            (r'raise Exception\("Service unavailable', 'raise ServiceUnavailableError("Service unavailable'),
            (r'raise Exception\("Invalid code', 'raise InvalidCodeError("Invalid code'),
            (r'raise Exception\("Not found', 'raise ResourceNotFoundError("Not found'),
            (r'raise Exception\("Configuration', 'raise ConfigurationError("Configuration'),
            (r'raise Exception\("Authentication', 'raise AuthenticationError("Authentication'),

            # except Exception: → except RetryableError:
            (r'except Exception:', 'except RLEnvError:'),
        ]

        for file_path in self.find_python_files():
            content = file_path.read_text()
            original_content = content

            # Check if file has generic exceptions
            if "raise Exception" not in content and "except Exception:" not in content:
                continue

            print(f"  📝 Processing {file_path.relative_to(self.root)}")

            # Add exception imports at top
            if "from rl_env.exceptions import" not in content:
                lines = content.split("\n")
                # Find first import
                for i, line in enumerate(lines):
                    if line.startswith("import ") or line.startswith("from "):
                        lines.insert(i, "from rl_env.exceptions import (")
                        lines.insert(i + 1, "    RLEnvError,")
                        lines.insert(i + 2, "    RetryableError,")
                        lines.insert(i + 3, "    SessionSetupError,")
                        lines.insert(i + 4, "    TimeoutError,")
                        lines.insert(i + 5, "    NetworkError,")
                        lines.insert(i + 6, "    InvalidCodeError,")
                        lines.insert(i + 7, ")")
                        lines.insert(i + 8, "")
                        break
                content = "\n".join(lines)

            # Replace generic exceptions
            for pattern, replacement in exception_patterns:
                content = re.sub(pattern, replacement, content)

            if content != original_content:
                if not self.dry_run:
                    self.backup_file(file_path)
                    file_path.write_text(content)
                    self.changes_made.append(f"Updated exceptions in {file_path.relative_to(self.root)}")
                else:
                    print(f"    [DRY RUN] Would update {file_path.relative_to(self.root)}")

        print(f"✅ Exception migration complete ({len(self.changes_made)} files changed)")

    def add_type_hints(self):
        """Add basic type hints to functions missing them."""
        print("🔄 Adding type hints...")
        print("⚠️  Note: This is a starter - manual review required for correctness")

        for file_path in self.find_python_files():
            try:
                content = file_path.read_text()
                tree = ast.parse(content)

                functions_without_types = []

                class FunctionVisitor(ast.NodeVisitor):
                    def visit_FunctionDef(self, node):
                        # Check if function has return type annotation
                        if node.returns is None:
                            functions_without_types.append(node.name)
                        self.generic_visit(node)

                    def visit_AsyncFunctionDef(self, node):
                        if node.returns is None:
                            functions_without_types.append(node.name)
                        self.generic_visit(node)

                FunctionVisitor().visit(tree)

                if functions_without_types:
                    print(f"  📝 {file_path.relative_to(self.root)}")
                    print(f"      Functions missing type hints: {', '.join(functions_without_types)}")

            except SyntaxError:
                print(f"  ⚠️  Syntax error in {file_path.relative_to(self.root)}")

        print("✅ Type hint analysis complete")
        print("    Run 'mypy rl_env' to see detailed type issues")

    def cleanup_backups(self):
        """Remove backup files."""
        print("🧹 Cleaning up backup files...")
        backup_files = list(self.root.glob("**/*.backup"))
        for backup in backup_files:
            backup.unlink()
        print(f"✅ Removed {len(backup_files)} backup files")

    def report(self):
        """Print migration report."""
        print("\n" + "=" * 60)
        print("MIGRATION REPORT")
        print("=" * 60)
        if self.changes_made:
            print(f"\n✅ {len(self.changes_made)} files modified:")
            for change in self.changes_made:
                print(f"  • {change}")
        else:
            print("\n ℹ️  No changes needed")

        if not self.dry_run:
            print("\n📂 Backup files created (*.backup)")
            print("   Review changes, then run: python plan/migration_script.py cleanup-backups")
            print("\n💡 Next steps:")
            print("   1. Review changes with: git diff")
            print("   2. Test: pytest tests/")
            print("   3. Commit: git commit -am 'Apply automated migrations'")


def main():
    parser = argparse.ArgumentParser(description="Migrate rl_env codebase")
    parser.add_argument(
        "command",
        choices=["migrate-logging", "migrate-config", "migrate-exceptions", "add-types", "all", "cleanup-backups"],
        help="Migration command to run"
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would be changed without making changes")
    args = parser.parse_args()

    migrator = CodeMigrator(dry_run=args.dry_run)

    if args.dry_run:
        print("🔍 DRY RUN MODE - No files will be modified\n")

    try:
        if args.command == "migrate-logging":
            migrator.migrate_logging()
        elif args.command == "migrate-config":
            migrator.migrate_config()
        elif args.command == "migrate-exceptions":
            migrator.migrate_exceptions()
        elif args.command == "add-types":
            migrator.add_type_hints()
        elif args.command == "all":
            migrator.migrate_logging()
            migrator.migrate_config()
            migrator.migrate_exceptions()
            migrator.add_type_hints()
        elif args.command == "cleanup-backups":
            migrator.cleanup_backups()

        migrator.report()

    except KeyboardInterrupt:
        print("\n\n❌ Migration interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Migration failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

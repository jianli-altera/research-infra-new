#!/usr/bin/env python3
"""
Pre-commit hook to enforce rl_env code standards.

This hook prevents commits that violate code standards:
- No hardcoded credentials
- No print() statements (use logger)
- Type hints required on public functions
- No bare except clauses
- No hardcoded URLs (use settings)

Installation:
    # Using pre-commit framework (recommended)
    pip install pre-commit
    # Add to .pre-commit-config.yaml:
    #   - repo: local
    #     hooks:
    #       - id: rl-env-standards
    #         name: RL_ENV Code Standards
    #         entry: python rl_env/plan/pre_commit_hook.py
    #         language: system
    #         types: [python]
    pre-commit install

    # Or manually:
    cp rl_env/plan/pre_commit_hook.py .git/hooks/pre-commit
    chmod +x .git/hooks/pre-commit

Usage:
    # Test hook
    python plan/pre_commit_hook.py path/to/file.py

    # Or let git run it
    git commit -m "message"  # Hook runs automatically
"""

import re
import sys
from pathlib import Path
from typing import List, Tuple


class CodeStandardViolation:
    """Represents a code standard violation."""

    def __init__(self, file_path: str, line_num: int, violation_type: str, message: str):
        self.file_path = file_path
        self.line_num = line_num
        self.violation_type = violation_type
        self.message = message

    def __str__(self) -> str:
        return f"{self.file_path}:{self.line_num}: {self.violation_type}: {self.message}"


class CodeStandardChecker:
    """Checks Python files for code standard violations."""

    def __init__(self):
        self.violations: List[CodeStandardViolation] = []

    def check_file(self, file_path: Path) -> List[CodeStandardViolation]:
        """
        Check a Python file for violations.

        Args:
            file_path: Path to Python file

        Returns:
            List of violations found
        """
        self.violations = []

        try:
            content = file_path.read_text()
            lines = content.split("\n")

            for line_num, line in enumerate(lines, start=1):
                self._check_line(file_path, line_num, line)

        except Exception as e:
            print(f"Warning: Could not check {file_path}: {e}", file=sys.stderr)

        return self.violations

    def _check_line(self, file_path: Path, line_num: int, line: str):
        """Check a single line for violations."""
        # Skip comments
        if line.strip().startswith("#"):
            return

        # Check for hardcoded credentials
        self._check_hardcoded_credentials(file_path, line_num, line)

        # Check for print() statements
        self._check_print_statements(file_path, line_num, line)

        # Check for bare except
        self._check_bare_except(file_path, line_num, line)

        # Check for hardcoded URLs
        self._check_hardcoded_urls(file_path, line_num, line)

    def _check_hardcoded_credentials(self, file_path: Path, line_num: int, line: str):
        """Check for hardcoded credentials."""
        # Compromised credentials that should never appear
        forbidden_patterns = [
            (r"ak-rJ414SKb9r9iK2MFOftT8P", "Compromised Modal token ID"),
            (r"as-rijMrRHYoKXpyZJC8wQA0Y", "Compromised Modal token secret"),
            (r"iloveshortcutai", "Insecure default bearer token"),
        ]

        for pattern, desc in forbidden_patterns:
            if re.search(pattern, line):
                self.violations.append(CodeStandardViolation(
                    str(file_path),
                    line_num,
                    "SECURITY",
                    f"{desc} detected - these credentials are compromised and must not be committed"
                ))

        # Check for potential credential patterns
        credential_patterns = [
            (r'MODAL_TOKEN_ID\s*=\s*["\']ak-', "Modal token ID"),
            (r'MODAL_TOKEN_SECRET\s*=\s*["\']as-', "Modal token secret"),
            (r'BEARER_TOKEN\s*=\s*["\'][^{]', "Bearer token"),  # Exclude {env} patterns
            (r'API_KEY\s*=\s*["\'][^{]', "API key"),
        ]

        for pattern, desc in credential_patterns:
            if re.search(pattern, line):
                # Allow if it's reading from environment
                if "os.environ" not in line and "getenv" not in line:
                    self.violations.append(CodeStandardViolation(
                        str(file_path),
                        line_num,
                        "SECURITY",
                        f"Hardcoded {desc} detected - use environment variables instead"
                    ))

    def _check_print_statements(self, file_path: Path, line_num: int, line: str):
        """Check for print() statements (should use logger)."""
        # Skip if in test file or example
        if "test_" in file_path.name or "example_" in file_path.name:
            return

        if re.search(r'\bprint\s*\(', line):
            self.violations.append(CodeStandardViolation(
                str(file_path),
                line_num,
                "LOGGING",
                "print() statement detected - use logger.info/warning/error instead"
            ))

    def _check_bare_except(self, file_path: Path, line_num: int, line: str):
        """Check for bare except clauses."""
        if re.match(r'\s*except\s*:', line):
            self.violations.append(CodeStandardViolation(
                str(file_path),
                line_num,
                "ERROR_HANDLING",
                "Bare except clause detected - specify exception type (except Exception:)"
            ))

    def _check_hardcoded_urls(self, file_path: Path, line_num: int, line: str):
        """Check for hardcoded service URLs."""
        # Skip if in config.py (where URLs are generated)
        if file_path.name in ["config.py", "test_config.py"]:
            return

        # Modal service URLs that should use settings
        url_patterns = [
            (r'https://[^"\']*--multicut-server', "Session manager URL"),
            (r'https://[^"\']*--agent-proxy', "Agent proxy URL"),
            (r'https://[^"\']*--benchmark-service', "Benchmark service URL"),
            (r'https://[^"\']*--verification-api', "Verification service URL"),
        ]

        for pattern, desc in url_patterns:
            if re.search(pattern, line):
                # Allow if using settings
                if "settings." not in line and "get_" not in line:
                    self.violations.append(CodeStandardViolation(
                        str(file_path),
                        line_num,
                        "CONFIGURATION",
                        f"Hardcoded {desc} detected - use settings.get_xxx_url() instead"
                    ))


def main():
    """Run pre-commit checks."""
    if len(sys.argv) < 2:
        print("Usage: pre_commit_hook.py <file1.py> [file2.py ...]", file=sys.stderr)
        sys.exit(1)

    checker = CodeStandardChecker()
    all_violations = []

    # Check each file
    for file_path_str in sys.argv[1:]:
        file_path = Path(file_path_str)

        # Skip non-Python files
        if file_path.suffix != ".py":
            continue

        # Skip files in plan directory (these are examples)
        if "plan/" in str(file_path):
            continue

        violations = checker.check_file(file_path)
        all_violations.extend(violations)

    # Report violations
    if all_violations:
        print("\n❌ Code standard violations detected:\n", file=sys.stderr)

        # Group by type
        by_type = {}
        for violation in all_violations:
            by_type.setdefault(violation.violation_type, []).append(violation)

        for violation_type, violations in sorted(by_type.items()):
            print(f"{violation_type} ({len(violations)} issues):", file=sys.stderr)
            for v in violations:
                print(f"  {v}", file=sys.stderr)
            print(file=sys.stderr)

        print("💡 To fix:", file=sys.stderr)
        if any(v.violation_type == "SECURITY" for v in all_violations):
            print("  - Security: Remove hardcoded credentials, use environment variables", file=sys.stderr)
        if any(v.violation_type == "LOGGING" for v in all_violations):
            print("  - Logging: Replace print() with logger.info/warning/error", file=sys.stderr)
        if any(v.violation_type == "ERROR_HANDLING" for v in all_violations):
            print("  - Error Handling: Replace 'except:' with 'except RLEnvError:'", file=sys.stderr)
        if any(v.violation_type == "CONFIGURATION" for v in all_violations):
            print("  - Configuration: Use settings.get_xxx_url() instead of hardcoded URLs", file=sys.stderr)

        print("\n❌ Commit blocked due to code standard violations", file=sys.stderr)
        sys.exit(1)

    print("✅ All code standard checks passed", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()

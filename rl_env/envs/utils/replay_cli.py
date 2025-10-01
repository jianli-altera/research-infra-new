#!/usr/bin/env python3
"""
Command-line interface for replaying Jupyter notebooks.

Usage:

    # Replay entire notebook with defaults
    uv run python -m rl_env.envs.utils.replay_cli

    # Replay entire notebook with custom task and instance IDs
    uv run python -m rl_env.envs.utils.replay_cli my_task my_instance

    # Replay entire notebook
    uv run python -m rl_env.envs.utils.replay_cli my_task my_instance

    # Replay specific cell range (cells 0-5)
    uv run python -m rl_env.envs.utils.replay_cli my_task my_instance --start 0 --end 5

    # Include markdown cells in replay
    uv run python -m rl_env.envs.utils.replay_cli my_task my_instance --include-markdown

    # Custom run ID and timeout
    uv run python -m rl_env.envs.utils.replay_cli my_task my_instance --run-id custom_run --timeout 600

    # Verify the run
    uv run python -m rl_env.envs.utils.replay_cli my_task my_instance --verify
"""

import argparse
from pathlib import Path

from rl_env.envs.utils.replay_notebook import replay_notebook


def main():
    """Run notebook replay from command line."""
    parser = argparse.ArgumentParser(
        description="Replay a Jupyter notebook cell by cell"
    )

    # Direct arguments (no subcommands)
    parser.add_argument("--task-id", help="Task ID", default="Task_3")
    parser.add_argument(
        "--instance-id", help="Instance ID", default="test_imports_1758820801"
    )
    parser.add_argument("--notebook", type=Path, help="Path to the .ipynb file")
    parser.add_argument("--run-id", help="Custom run ID (optional)")
    parser.add_argument(
        "--start", type=int, default=0, help="Starting cell index (0-based)"
    )
    parser.add_argument("--end", type=int, help="Ending cell index (inclusive)")
    parser.add_argument(
        "--include-markdown", action="store_true", help="Include markdown cells"
    )
    parser.add_argument(
        "--timeout", type=int, default=300, help="HTTP timeout in seconds"
    )
    parser.add_argument("--verify", action="store_true", help="Verify the run")

    args = parser.parse_args()

    try:
        success = replay_notebook(
            task_id=args.task_id,
            instance_id=args.instance_id,
            notebook_path=args.notebook,
            run_id=args.run_id,
            start_cell=args.start,
            end_cell=args.end,
            skip_markdown=not args.include_markdown,
            timeout=args.timeout,
            verify=args.verify,
        )
        exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n🛑 Interrupted by user. Cleanup handled by replay_notebook.")
        exit(130)  # Standard exit code for SIGINT
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        exit(1)


if __name__ == "__main__":
    main()

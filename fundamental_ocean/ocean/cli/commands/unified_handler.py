"""Unified command handler for ocean db and ocean select.

This module provides a single handler that processes both db and select commands
using the same underlying query logic.
"""

import sys

from fundamental_ocean.ocean.core.ocean import Ocean
from fundamental_ocean.ocean.core.unified_query import UnifiedQueryHandler
from fundamental_ocean.ocean.core.filesystem import OceanFilesystem


def handle_unified_query(ocean: Ocean, args, mode: str):
    """Handle both ocean db and ocean select commands with unified logic.

    Args:
        ocean: Ocean instance
        args: Parsed command line arguments
        mode: "display" for ocean db, "manifest" for ocean select
    """
    # Get the command (subcommand)
    command = args.db_command if mode == "display" else args.select_command

    # Skip non-query commands for db mode
    if mode == "display" and command in ["examples", "schema", "import"]:
        # These are handled separately in db.py
        return False

    # Initialize unified handler
    handler = UnifiedQueryHandler(ocean.profile_config.registry.dsn)

    try:
        # Build common parameters
        params = {
            "mode": mode,
            "query_type": command,
            "filter": getattr(args, "filter", None),
            "where": getattr(args, "where", None),
            "having": getattr(args, "having", None),
            "exclude_fields": getattr(args, "exclude", None),
        }

        # Add mode-specific parameters
        if mode == "display":
            params.update(
                {
                    "limit": getattr(args, "limit", None),
                    "output_format": getattr(args, "format", "table"),
                }
            )
        else:  # manifest mode
            params.update(
                {
                    "dataset": args.dataset,
                    "split": getattr(args, "split", "train"),
                    "sample": getattr(args, "sample", None),
                    "seed": getattr(args, "seed", None),
                    "out_run_id": getattr(args, "out_run_id", None),
                }
            )

        # Add command-specific parameters
        if command == "raw":
            params["raw_query"] = args.query
        elif command == "alias":
            params["alias_name"] = args.alias_name
            # Parse alias parameters
            if hasattr(args, "params"):
                from fundamental_ocean.ocean.cli.commands.db import parse_alias_params
                from fundamental_ocean.ocean.db.aliases import AliasManager

                alias_manager = AliasManager()
                alias = alias_manager.get_alias(args.alias_name)
                if alias:
                    params["alias_params"] = parse_alias_params(alias, args.params)

        # Execute the query
        result = handler.execute(**params)

        if mode == "display":
            # Print the formatted output
            print(result)
        else:  # manifest mode
            # Save the manifest
            manifest = result

            # Determine output path
            if hasattr(args, "out") and args.out:
                output_path = args.out
            else:
                # Auto-generate path
                fs = OceanFilesystem(ocean.config, ocean.profile)
                output_path = fs.construct_uri(
                    template="manifests",
                    dataset=args.dataset,
                    split=args.split,
                    filename=f"{manifest.run_id}.jsonl",
                )
                if not output_path.endswith(".jsonl"):
                    output_path = f"{output_path}/{manifest.run_id}.jsonl"

            # Save manifest
            manifest.save(output_path)

            # Print summary
            stats = manifest.stats()
            print(f"✅ Created manifest: {output_path}")
            print(f"   Run ID: {manifest.run_id}")
            print(f"   Entries: {stats['entry_count']}")
            print(f"   Total size: {stats['total_mb']:.2f} MB")
            print(f"   Unique tasks: {stats['unique_tasks']}")
            if stats["sources"]:
                print(f"   Sources: {', '.join(stats['sources'])}")

            # Show physical path if using ocean:// URI
            if str(output_path).startswith("ocean://"):
                physical_path = fs.resolve_uri(output_path)
                print(f"   Physical path: {physical_path}")

        return True

    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        if mode == "manifest":
            import traceback

            print("\nFull traceback:", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
        sys.exit(1)
    finally:
        handler.disconnect()

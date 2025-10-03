#!/usr/bin/env python3
"""Chat command for the Ocean Agent."""

import argparse
import sys
from typing import Optional

from fundamental_ocean.analyze.agent import OceanAgent
from fundamental_ocean.analyze.modal_agent import ModalOceanAgent


def add_chat_commands(subparsers):
    """Add chat command to the CLI."""
    chat_parser = subparsers.add_parser(
        "chat",
        help="Chat with the Ocean Agent about benchmark runs"
    )
    
    chat_parser.add_argument(
        "benchmark_run_id",
        help="Benchmark run ID to analyze"
    )
    
    chat_parser.add_argument(
        "--model",
        default="claude-3-5-sonnet-20241022",
        help="Model to use (e.g., gpt-4o, claude-3-5-sonnet-20241022) (default: claude-3-5-sonnet-20241022)"
    )
    
    chat_parser.add_argument(
        "--temperature",
        type=float,
        default=0.1,
        help="Temperature for the model (default: 0.1)"
    )


def handle_chat_command(ocean, args):
    """Handle the chat command."""
    try:
        # Determine which model to use based on model name
        use_anthropic = args.model.startswith("claude")
        
        # Choose agent type based on modal flag
        if hasattr(args, 'modal') and args.modal:
            print("Initializing Modal-enabled agent with code execution capabilities...")
            agent = ModalOceanAgent(
                model_name=args.model, 
                temperature=args.temperature,
                use_anthropic=use_anthropic,
                ocean_db=ocean.db,
                benchmark_run_id=args.benchmark_run_id
            )
        else:
            # Initialize the standard agent with ocean database instance and benchmark run ID
            agent = OceanAgent(
                model_name=args.model, 
                temperature=args.temperature,
                use_anthropic=use_anthropic,
                ocean_db=ocean.db,
                benchmark_run_id=args.benchmark_run_id
            )
        
        # Interactive mode only (no single message mode)
        print(f"🤖 Ocean Agent - Analyzing benchmark run: {args.benchmark_run_id}")
        print("Type 'quit' or 'exit' to end the conversation.")
        print("=" * 60)
        
        while True:
            try:
                user_input = input("\n👤 You: ").strip()
                
                if user_input.lower() in ['quit', 'exit', 'q']:
                    print("\n👋 Goodbye!")
                    break
                
                if not user_input:
                    continue
                
                print("\n🤖 Ocean Agent: ", end="", flush=True)
                response = agent.chat(user_input, args.benchmark_run_id)
                print(response)
                
            except KeyboardInterrupt:
                print("\n\n👋 Goodbye!")
                break
            except EOFError:
                print("\n\n👋 Goodbye!")
                break
                    
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)

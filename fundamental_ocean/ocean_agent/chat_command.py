#!/usr/bin/env python3
"""Chat command for the Ocean Agent."""

import argparse
import sys
from typing import Optional

from fundamental_ocean.ocean_agent.agent import OceanAgent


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
        "--message", "-m",
        help="Specific message to send to the agent (if not provided, will start interactive mode)"
    )
    
    chat_parser.add_argument(
        "--model",
        default="gpt-4o-mini",
        help="OpenAI model to use (default: gpt-4o-mini)"
    )
    
    chat_parser.add_argument(
        "--temperature",
        type=float,
        default=0.1,
        help="Temperature for the model (default: 0.1)"
    )
    
    chat_parser.add_argument(
        "--use-anthropic",
        action="store_true",
        default=True,
        help="Use Anthropic Sonnet (latest) instead of OpenAI (default: True)"
    )
    
    chat_parser.add_argument(
        "--use-openai",
        action="store_true",
        help="Use OpenAI instead of Anthropic (overrides --use-anthropic)"
    )


def handle_chat_command(ocean, args):
    """Handle the chat command."""
    try:
        # Determine which model to use
        use_anthropic = args.use_anthropic and not args.use_openai
        
        # Initialize the agent with ocean database instance and benchmark run ID
        agent = OceanAgent(
            model_name=args.model, 
            temperature=args.temperature,
            use_anthropic=use_anthropic,
            ocean_db=ocean.db,
            benchmark_run_id=args.benchmark_run_id
        )
        
        if args.message:
            # Single message mode
            response = agent.chat(args.message, args.benchmark_run_id)
            print(response)
        else:
            # Interactive mode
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

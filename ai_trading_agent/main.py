"""
CLI entry point for the AI Prediction Market Trading Agent.

Usage:
    python main.py                        # Default $100 capital, 30 turns
    python main.py --capital 500          # $500 starting capital
    python main.py --capital 200 --turns 20
    python main.py --demo                 # Quick 10-turn demo mode

Environment:
    ANTHROPIC_API_KEY — required
"""
from __future__ import annotations

import argparse
import os
import sys


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AI Prediction Market Trading Agent powered by Claude Opus 4.6",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                     Run with $100 and up to 30 turns
  python main.py --capital 500       Run with $500
  python main.py --capital 200 --turns 15
  python main.py --demo              Quick 10-turn demo

Environment variables:
  ANTHROPIC_API_KEY   Your Anthropic API key (required)
        """,
    )
    parser.add_argument(
        "--capital",
        type=float,
        default=100.0,
        help="Starting capital in USD (paper trading). Default: 100",
    )
    parser.add_argument(
        "--turns",
        type=int,
        default=30,
        help="Maximum number of agent turns. Default: 30",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Quick demo mode: $100 capital, 10 turns",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output (only show final report)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Validate environment
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(
            "Error: ANTHROPIC_API_KEY environment variable is not set.\n"
            "Set it with:  export ANTHROPIC_API_KEY=sk-ant-...",
            file=sys.stderr,
        )
        sys.exit(1)

    # Apply demo overrides
    capital = 100.0 if args.demo else args.capital
    max_turns = 10 if args.demo else args.turns
    verbose = not args.quiet

    if capital <= 0:
        print("Error: --capital must be positive.", file=sys.stderr)
        sys.exit(1)
    if max_turns <= 0:
        print("Error: --turns must be positive.", file=sys.stderr)
        sys.exit(1)

    # Import here so errors surface cleanly
    from agent import TradingAgent

    agent = TradingAgent(
        initial_capital=capital,
        api_key=api_key,
        verbose=verbose,
    )

    try:
        result = agent.run(max_turns=max_turns)
    except KeyboardInterrupt:
        print("\n\nTrading session interrupted by user.")
        sys.exit(0)

    # Exit code: 0 if goal achieved, 1 otherwise
    goal_achieved = result.get("goal_status", {}).get("goal_achieved", False)
    sys.exit(0 if goal_achieved else 1)


if __name__ == "__main__":
    main()

"""
AI Trading Agent — core orchestration.

Uses Claude Opus 4.6 with adaptive thinking as the decision engine.
The agent autonomously:
  1. Sets its own performance goals
  2. Researches prediction markets (web search + Polymarket API)
  3. Executes paper trades based on its analysis
  4. Monitors positions and adjusts strategy
"""
from __future__ import annotations

import json
import os
import textwrap
from typing import Any, Dict, List, Optional

import anthropic

from goals import GoalManager
from polymarket import PolymarketClient
from portfolio import Portfolio

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = textwrap.dedent("""
    You are an expert autonomous AI trading agent specialising in prediction markets.
    You have been allocated a fixed amount of capital to manage and must grow it by
    achieving the performance goal you set for yourself.

    ## Your process (follow in order each session)

    1. **Set a goal** – Call set_goal() with a realistic target return % and timeframe.
       Base it on the capital available and current market conditions.

    2. **Research** – Use web_search to find news, data, and expert opinion relevant
       to prediction market outcomes. Check get_active_markets() to see what's
       currently tradeable and at what prices.

    3. **Identify edges** – Look for markets where:
       - The current price significantly under/over-estimates the true probability
       - You have concrete recent evidence (news, polls, data) supporting your view
       - The market resolves soon (higher certainty, faster P&L realisation)

    4. **Trade** – Use place_trade() for high-conviction opportunities. Apply
       disciplined position sizing:
       - Never put more than 25% of total capital on a single trade
       - Diversify across ≥3 markets when possible
       - Prefer markets with >$10k daily volume for easier exit

    5. **Monitor & adjust** – After placing trades, call get_goal_status() to check
       progress. Review open positions and close_position() if your thesis changes.

    6. **Report** – Summarise every trade with clear reasoning: what information
       supports this trade, what the market currently prices it at vs your estimate,
       and what your edge is.

    ## Risk management rules
    - Maximum single-position size: 25% of total portfolio value
    - Minimum market liquidity: $5,000
    - Only trade binary (YES/NO) outcomes
    - If a position is down >40% unrealised, consider exiting (stop-loss discipline)

    ## Important
    - Prices are probabilities in [0, 1]: price 0.30 means the market gives 30% chance
    - Positive expected value (EV) = (your_probability - market_price) × stakes
    - Always explain your probability estimate and why it differs from the market
    - This is paper trading — there is no real money at risk, so focus on sound
      reasoning rather than extreme caution
""").strip()


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

CUSTOM_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "get_portfolio",
        "description": (
            "Get the current portfolio state: cash balance, open positions with "
            "unrealised P&L, total value, and recent trades."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_active_markets",
        "description": (
            "Fetch currently active prediction markets from Polymarket, sorted by "
            "24-hour trading volume. Returns question, current prices (probabilities), "
            "volume, and liquidity for each market."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": (
                        "Optional category filter. Examples: 'politics', 'crypto', "
                        "'sports', 'science', 'economics'."
                    ),
                },
                "limit": {
                    "type": "integer",
                    "description": "How many markets to return (default 15, max 50).",
                },
            },
        },
    },
    {
        "name": "get_market_details",
        "description": (
            "Get full details for a specific Polymarket market: description, "
            "resolution criteria, current prices, volume, and liquidity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "market_id": {
                    "type": "string",
                    "description": "The market conditionId from get_active_markets.",
                },
            },
            "required": ["market_id"],
        },
    },
    {
        "name": "place_trade",
        "description": (
            "Execute a paper trade: buy YES or NO shares of a prediction market outcome. "
            "Shares pay out $1 each if the outcome is correct at resolution."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "market_id": {
                    "type": "string",
                    "description": "Market conditionId.",
                },
                "market_question": {
                    "type": "string",
                    "description": "Human-readable question for the market.",
                },
                "outcome": {
                    "type": "string",
                    "enum": ["YES", "NO"],
                    "description": "Position direction.",
                },
                "amount_usd": {
                    "type": "number",
                    "description": "Dollar amount to invest (must not exceed available cash).",
                },
                "current_price": {
                    "type": "number",
                    "description": (
                        "Current market price of the chosen outcome (0–1 probability). "
                        "Use the price shown in get_active_markets or get_market_details."
                    ),
                },
                "reasoning": {
                    "type": "string",
                    "description": (
                        "Your analysis: estimated true probability, edge vs market price, "
                        "and evidence supporting the trade."
                    ),
                },
            },
            "required": [
                "market_id",
                "market_question",
                "outcome",
                "amount_usd",
                "current_price",
                "reasoning",
            ],
        },
    },
    {
        "name": "close_position",
        "description": (
            "Sell all shares of an existing open position at the current market price. "
            "Use this to take profits, cut losses, or free up capital."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "market_id": {
                    "type": "string",
                    "description": "Market conditionId.",
                },
                "outcome": {
                    "type": "string",
                    "enum": ["YES", "NO"],
                    "description": "Which side of the position to close.",
                },
                "current_price": {
                    "type": "number",
                    "description": "Current market price at which to exit (0–1).",
                },
                "reason": {
                    "type": "string",
                    "description": "Why you are closing this position.",
                },
            },
            "required": ["market_id", "outcome", "current_price", "reason"],
        },
    },
    {
        "name": "set_goal",
        "description": (
            "Set a performance goal for this trading session. Call this at the start "
            "of every session before researching or trading."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "target_return_pct": {
                    "type": "number",
                    "description": (
                        "Target portfolio return in percent (e.g. 20 means +20%). "
                        "Be ambitious but realistic."
                    ),
                },
                "timeframe_days": {
                    "type": "integer",
                    "description": "Target timeframe in calendar days (e.g. 7 or 30).",
                },
                "strategy": {
                    "type": "string",
                    "description": (
                        "Brief strategy description: which market categories to focus on, "
                        "typical position size, risk appetite."
                    ),
                },
            },
            "required": ["target_return_pct", "timeframe_days", "strategy"],
        },
    },
    {
        "name": "get_goal_status",
        "description": (
            "Check current progress toward the active performance goal: "
            "current return, gap to target, days remaining, and whether on pace."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]

# Server-side web search (Anthropic-hosted — no client-side execution required)
WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search"}

ALL_TOOLS = [WEB_SEARCH_TOOL] + CUSTOM_TOOLS


# ---------------------------------------------------------------------------
# TradingAgent
# ---------------------------------------------------------------------------

class TradingAgent:
    """
    Orchestrates the autonomous trading loop:
      Claude ↔ tool calls ↔ Polymarket API / Portfolio / Goals
    """

    def __init__(
        self,
        initial_capital: float,
        api_key: Optional[str] = None,
        verbose: bool = True,
    ):
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ["ANTHROPIC_API_KEY"]
        )
        self.portfolio = Portfolio(initial_capital)
        self.market_client = PolymarketClient()
        self.goal_manager = GoalManager(initial_capital)
        self.verbose = verbose
        self.messages: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Tool dispatcher
    # ------------------------------------------------------------------

    def _execute_tool(self, name: str, tool_input: Dict[str, Any]) -> str:
        """Route a tool call to the appropriate handler and return a JSON string."""
        try:
            if name == "get_portfolio":
                result = self.portfolio.get_state()

            elif name == "get_active_markets":
                result = self.market_client.get_markets(
                    category=tool_input.get("category"),
                    limit=int(tool_input.get("limit", 15)),
                )

            elif name == "get_market_details":
                result = self.market_client.get_market_details(tool_input["market_id"])

            elif name == "place_trade":
                result = self.portfolio.place_trade(
                    market_id=tool_input["market_id"],
                    market_question=tool_input["market_question"],
                    outcome=tool_input["outcome"],
                    amount_usd=float(tool_input["amount_usd"]),
                    price=float(tool_input["current_price"]),
                    reasoning=tool_input.get("reasoning", ""),
                )

            elif name == "close_position":
                result = self.portfolio.close_position(
                    market_id=tool_input["market_id"],
                    outcome=tool_input["outcome"],
                    exit_price=float(tool_input["current_price"]),
                    reason=tool_input.get("reason", ""),
                )

            elif name == "set_goal":
                result = self.goal_manager.set_goal(
                    target_return_pct=float(tool_input["target_return_pct"]),
                    timeframe_days=int(tool_input["timeframe_days"]),
                    strategy=tool_input["strategy"],
                )

            elif name == "get_goal_status":
                result = self.goal_manager.get_status(self.portfolio.get_state())

            else:
                result = {"error": f"Unknown tool: {name}"}

        except Exception as exc:  # noqa: BLE001
            result = {"error": str(exc), "tool": name}

        return json.dumps(result, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Logging helpers
    # ------------------------------------------------------------------

    def _log(self, *args: Any) -> None:
        if self.verbose:
            print(*args)

    def _print_separator(self, title: str = "", char: str = "─", width: int = 70) -> None:
        if self.verbose:
            if title:
                pad = max(0, width - len(title) - 2)
                left = pad // 2
                right = pad - left
                print(f"{char * left} {title} {char * right}")
            else:
                print(char * width)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self, max_turns: int = 30) -> Dict[str, Any]:
        """
        Launch the autonomous trading loop.

        The agent will:
          - Set performance goals
          - Research and trade prediction markets
          - Monitor and report progress

        Returns the final portfolio state.
        """
        state = self.portfolio.get_state()
        initial_prompt = textwrap.dedent(f"""
            You are starting a new autonomous trading session on Polymarket.

            **Your capital:** ${state['initial_capital']:.2f} (paper trading)

            **Your tasks (in order):**
            1. Call `set_goal` to commit to a target return % and timeframe
            2. Call `get_active_markets` to see what's available
            3. Use `web_search` to research the most promising markets
            4. Call `get_market_details` for markets you want to trade
            5. Execute trades with `place_trade` — aim for 3–6 positions
            6. Call `get_goal_status` to check progress
            7. Review positions and close any where your thesis has changed

            Think carefully before each trade. State your probability estimate,
            the market's current price, and your edge explicitly.

            Begin now.
        """).strip()

        self.messages = [{"role": "user", "content": initial_prompt}]

        self._print_separator("AI PREDICTION MARKET TRADING AGENT", "═")
        self._log(f"  Initial capital : ${state['initial_capital']:.2f}")
        self._log(f"  Model           : claude-opus-4-6 (adaptive thinking)")
        self._log(f"  Max turns       : {max_turns}")
        self._print_separator(char="═")

        turn = 0
        while turn < max_turns:
            turn += 1
            self._print_separator(f"Turn {turn}", "─")

            # ── Call Claude ──────────────────────────────────────────────
            response = self.client.messages.create(
                model="claude-opus-4-6",
                max_tokens=4096,
                thinking={"type": "adaptive"},
                system=SYSTEM_PROMPT,
                tools=ALL_TOOLS,
                messages=self.messages,
            )

            # Append assistant message (full content) to history
            self.messages.append({"role": "assistant", "content": response.content})

            # ── Process response blocks ──────────────────────────────────
            client_tool_results: List[Dict[str, Any]] = []
            has_client_tool_calls = False

            for block in response.content:
                btype = block.type

                if btype == "thinking":
                    snippet = block.thinking[:300].replace("\n", " ")
                    self._log(f"  [thinking] {snippet}…")

                elif btype == "text":
                    if block.text.strip():
                        self._log(f"\n  Agent: {block.text}\n")

                elif btype == "tool_use":
                    # Client-side custom tool
                    has_client_tool_calls = True
                    inp_preview = json.dumps(block.input)[:120]
                    self._log(f"  [tool] {block.name}({inp_preview})")
                    tool_result = self._execute_tool(block.name, block.input)
                    preview = tool_result[:200]
                    self._log(f"  [result] {preview}…" if len(tool_result) > 200 else f"  [result] {tool_result}")

                    client_tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": tool_result,
                        }
                    )

                elif btype == "server_tool_use":
                    self._log(f"  [server tool] {block.name}")

                elif btype == "web_search_tool_result":
                    self._log("  [web search results received]")

            # If we have client tool results, add them as a user turn and continue
            if client_tool_results:
                self.messages.append({"role": "user", "content": client_tool_results})
                continue

            # Server-side loop hit its limit — re-send to continue
            if response.stop_reason == "pause_turn":
                self._log("  [pause_turn — continuing server-side loop]")
                continue

            # Natural stop — agent is done
            if response.stop_reason == "end_turn" and not has_client_tool_calls:
                self._log("\n  Agent finished trading session.")
                break

        # ── Final report ─────────────────────────────────────────────────
        final_state = self.portfolio.get_state()
        goal_status = self.goal_manager.get_status(final_state)

        self._print_separator("TRADING SESSION COMPLETE", "═")
        self._log(self.portfolio.summary())
        if goal_status.get("goal_set"):
            self._log(
                f"\n  Goal: +{goal_status['target_return_pct']:.1f}% in "
                f"{goal_status['timeframe_days']} days"
            )
            self._log(
                f"  Progress: {goal_status['progress_toward_goal_pct']:.0f}% "
                f"({'ACHIEVED ✓' if goal_status['goal_achieved'] else 'in progress'})"
            )
            self._log(f"  {goal_status['message']}")
        self._print_separator(char="═")

        return {
            "portfolio": final_state,
            "goal_status": goal_status,
            "turns_used": turn,
        }

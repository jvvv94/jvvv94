"""
Portfolio management for the AI prediction market trading agent.
Tracks cash balance, open positions, trade history, and P&L.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class Position:
    market_id: str
    market_question: str
    outcome: str          # "YES" or "NO"
    shares: float         # Number of shares held
    entry_price: float    # Average entry price (probability 0-1)
    amount_invested: float
    reasoning: str
    entry_time: str = field(default_factory=lambda: datetime.now().isoformat())
    current_price: float = 0.0  # Updated externally when available

    def __post_init__(self):
        if self.current_price == 0.0:
            self.current_price = self.entry_price

    @property
    def current_value(self) -> float:
        return self.shares * self.current_price

    @property
    def unrealized_pnl(self) -> float:
        return self.current_value - self.amount_invested

    @property
    def unrealized_pnl_pct(self) -> float:
        if self.amount_invested == 0:
            return 0.0
        return (self.unrealized_pnl / self.amount_invested) * 100

    def to_dict(self) -> dict:
        return {
            "market_id": self.market_id,
            "market_question": self.market_question,
            "outcome": self.outcome,
            "shares": round(self.shares, 4),
            "entry_price": round(self.entry_price, 4),
            "current_price": round(self.current_price, 4),
            "amount_invested": round(self.amount_invested, 2),
            "current_value": round(self.current_value, 2),
            "unrealized_pnl": round(self.unrealized_pnl, 2),
            "unrealized_pnl_pct": round(self.unrealized_pnl_pct, 1),
            "reasoning": self.reasoning,
            "entry_time": self.entry_time,
        }


class Portfolio:
    """
    Simulates a prediction market portfolio with paper trading.

    Prediction market mechanics:
      - Buying YES at price p for $X gives you (X/p) shares
      - Each share pays out $1 if the outcome is correct
      - Position value = shares × current_price
      - Profit if correct: shares × (1 - entry_price) per dollar invested
    """

    def __init__(self, initial_capital: float):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions: Dict[str, Position] = {}   # key: f"{market_id}_{outcome}"
        self.trade_history: List[dict] = []
        self.trade_count = 0

    # ------------------------------------------------------------------
    # Trading actions
    # ------------------------------------------------------------------

    def place_trade(
        self,
        market_id: str,
        market_question: str,
        outcome: str,
        amount_usd: float,
        price: float,
        reasoning: str,
    ) -> dict:
        """Buy shares of an outcome at the current price."""
        # Validate inputs
        if amount_usd <= 0:
            return {"success": False, "error": "Amount must be positive"}
        if amount_usd > self.cash:
            return {
                "success": False,
                "error": (
                    f"Insufficient funds. Available: ${self.cash:.2f}, "
                    f"Requested: ${amount_usd:.2f}"
                ),
            }
        if not (0 < price < 1):
            return {
                "success": False,
                "error": f"Invalid price {price}. Must be between 0 and 1 (probability).",
            }
        if outcome not in ("YES", "NO"):
            return {"success": False, "error": "Outcome must be 'YES' or 'NO'"}

        # Shares purchased = amount / price  (each share worth $1 if correct)
        shares = amount_usd / price

        position_key = f"{market_id}_{outcome}"
        if position_key in self.positions:
            # Average into existing position
            existing = self.positions[position_key]
            total_invested = existing.amount_invested + amount_usd
            total_shares = existing.shares + shares
            avg_price = total_invested / total_shares
            existing.shares = total_shares
            existing.entry_price = avg_price
            existing.amount_invested = total_invested
            existing.current_price = price
        else:
            self.positions[position_key] = Position(
                market_id=market_id,
                market_question=market_question,
                outcome=outcome,
                shares=shares,
                entry_price=price,
                amount_invested=amount_usd,
                reasoning=reasoning,
                current_price=price,
            )

        self.cash -= amount_usd
        self.trade_count += 1

        record = {
            "type": "BUY",
            "market_id": market_id,
            "market_question": market_question,
            "outcome": outcome,
            "amount_usd": round(amount_usd, 2),
            "price": round(price, 4),
            "shares": round(shares, 4),
            "timestamp": datetime.now().isoformat(),
        }
        self.trade_history.append(record)

        return {
            "success": True,
            "trade": record,
            "remaining_cash": round(self.cash, 2),
            "message": (
                f"Bought {shares:.2f} shares of {outcome} at {price:.3f} "
                f"(${price*100:.1f}¢ each) for ${amount_usd:.2f}. "
                f"Pays ${shares:.2f} if {outcome}."
            ),
        }

    def close_position(
        self,
        market_id: str,
        outcome: str,
        exit_price: float,
        reason: str,
    ) -> dict:
        """Sell all shares of an existing position at the current price."""
        position_key = f"{market_id}_{outcome}"
        if position_key not in self.positions:
            return {
                "success": False,
                "error": f"No open position for {market_id} / {outcome}",
            }
        if not (0 < exit_price < 1):
            return {
                "success": False,
                "error": f"Invalid exit price {exit_price}. Must be between 0 and 1.",
            }

        pos = self.positions[position_key]
        exit_value = pos.shares * exit_price
        pnl = exit_value - pos.amount_invested
        pnl_pct = (pnl / pos.amount_invested) * 100 if pos.amount_invested else 0.0

        self.cash += exit_value
        del self.positions[position_key]
        self.trade_count += 1

        record = {
            "type": "SELL",
            "market_id": market_id,
            "outcome": outcome,
            "shares": round(pos.shares, 4),
            "entry_price": round(pos.entry_price, 4),
            "exit_price": round(exit_price, 4),
            "amount_invested": round(pos.amount_invested, 2),
            "exit_value": round(exit_value, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 1),
            "reason": reason,
            "timestamp": datetime.now().isoformat(),
        }
        self.trade_history.append(record)

        return {
            "success": True,
            "trade": record,
            "remaining_cash": round(self.cash, 2),
            "message": (
                f"Closed {outcome} position at {exit_price:.3f}. "
                f"P&L: ${pnl:+.2f} ({pnl_pct:+.1f}%). "
                f"Cash received: ${exit_value:.2f}."
            ),
        }

    def update_position_price(self, market_id: str, outcome: str, price: float) -> None:
        """Update the mark-to-market price of a position."""
        key = f"{market_id}_{outcome}"
        if key in self.positions:
            self.positions[key].current_price = price

    # ------------------------------------------------------------------
    # State / reporting
    # ------------------------------------------------------------------

    def get_state(self) -> dict:
        positions_list = [p.to_dict() for p in self.positions.values()]
        total_position_value = sum(p.current_value for p in self.positions.values())
        total_value = self.cash + total_position_value
        total_pnl = total_value - self.initial_capital
        total_return_pct = (total_pnl / self.initial_capital) * 100

        return {
            "initial_capital": round(self.initial_capital, 2),
            "cash": round(self.cash, 2),
            "cash_pct": round((self.cash / self.initial_capital) * 100, 1),
            "position_value": round(total_position_value, 2),
            "total_value": round(total_value, 2),
            "total_pnl": round(total_pnl, 2),
            "total_return_pct": round(total_return_pct, 2),
            "open_positions": len(self.positions),
            "positions": positions_list,
            "trade_count": self.trade_count,
            "recent_trades": self.trade_history[-5:],
        }

    def summary(self) -> str:
        s = self.get_state()
        lines = [
            f"Portfolio Summary",
            f"  Cash:            ${s['cash']:.2f} ({s['cash_pct']:.1f}% of capital)",
            f"  Open positions:  {s['open_positions']} (${s['position_value']:.2f})",
            f"  Total value:     ${s['total_value']:.2f}",
            f"  P&L:             ${s['total_pnl']:+.2f} ({s['total_return_pct']:+.1f}%)",
            f"  Trades executed: {s['trade_count']}",
        ]
        if s["positions"]:
            lines.append("  Positions:")
            for p in s["positions"]:
                lines.append(
                    f"    [{p['outcome']}] {p['market_question'][:60]}... "
                    f"@ {p['entry_price']:.3f} → {p['current_price']:.3f} "
                    f"({p['unrealized_pnl_pct']:+.1f}%)"
                )
        return "\n".join(lines)

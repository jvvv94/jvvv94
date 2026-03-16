"""
Performance goal management for the AI trading agent.
The agent sets its own goals and tracks progress against them.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Optional


class GoalManager:
    """
    Tracks the agent's self-set performance goals.

    The agent calls set_goal() at the start of a session to commit to a target,
    then calls get_status() periodically to evaluate its progress.
    """

    def __init__(self, initial_capital: float):
        self.initial_capital = initial_capital
        self.goal: Optional[Dict] = None
        self.goal_set_at: Optional[datetime] = None

    # ------------------------------------------------------------------
    # Goal setting
    # ------------------------------------------------------------------

    def set_goal(
        self,
        target_return_pct: float,
        timeframe_days: int,
        strategy: str,
    ) -> dict:
        """
        Commit to a performance target.

        Args:
            target_return_pct: E.g. 15.0 means a 15% gain target.
            timeframe_days: Window in calendar days (e.g. 7).
            strategy: Free-text description of the planned approach.
        """
        if target_return_pct <= 0:
            return {"success": False, "error": "target_return_pct must be positive"}
        if timeframe_days <= 0:
            return {"success": False, "error": "timeframe_days must be positive"}

        target_value = self.initial_capital * (1 + target_return_pct / 100)
        deadline = datetime.now() + timedelta(days=timeframe_days)

        self.goal = {
            "target_return_pct": target_return_pct,
            "target_value": round(target_value, 2),
            "timeframe_days": timeframe_days,
            "deadline": deadline.isoformat(),
            "strategy": strategy,
        }
        self.goal_set_at = datetime.now()

        return {
            "success": True,
            "goal": self.goal,
            "message": (
                f"Goal set: grow ${self.initial_capital:.2f} → "
                f"${target_value:.2f} (+{target_return_pct:.1f}%) "
                f"within {timeframe_days} days."
            ),
        }

    # ------------------------------------------------------------------
    # Progress tracking
    # ------------------------------------------------------------------

    def get_status(self, portfolio_state: dict) -> dict:
        """
        Return current progress relative to the active goal.

        Args:
            portfolio_state: Output of Portfolio.get_state().
        """
        if not self.goal:
            return {
                "goal_set": False,
                "message": "No goal has been set yet. Use set_goal() to establish a target.",
                "current_return_pct": round(portfolio_state.get("total_return_pct", 0.0), 2),
                "current_value": round(portfolio_state.get("total_value", self.initial_capital), 2),
            }

        current_value = portfolio_state.get("total_value", self.initial_capital)
        current_return_pct = portfolio_state.get("total_return_pct", 0.0)
        target_return_pct = self.goal["target_return_pct"]
        target_value = self.goal["target_value"]

        # Progress toward goal (0–100 %)
        progress_pct = (
            (current_return_pct / target_return_pct) * 100
            if target_return_pct != 0
            else 0.0
        )
        progress_pct = max(0.0, min(progress_pct, 100.0))

        # Time remaining
        deadline = datetime.fromisoformat(self.goal["deadline"])
        now = datetime.now()
        days_elapsed = (now - self.goal_set_at).total_seconds() / 86_400  # type: ignore[operator]
        days_remaining = max(0.0, (deadline - now).total_seconds() / 86_400)
        time_used_pct = (days_elapsed / self.goal["timeframe_days"]) * 100

        goal_achieved = current_value >= target_value

        # Simple pace check: is the return keeping up with time elapsed?
        expected_return_at_pace = target_return_pct * (time_used_pct / 100)
        on_pace = current_return_pct >= expected_return_at_pace * 0.8  # 20% tolerance

        return {
            "goal_set": True,
            "goal_achieved": goal_achieved,
            "on_pace": on_pace,
            # Current state
            "current_value": round(current_value, 2),
            "current_return_pct": round(current_return_pct, 2),
            # Goal targets
            "target_return_pct": target_return_pct,
            "target_value": target_value,
            "strategy": self.goal["strategy"],
            # Progress metrics
            "progress_toward_goal_pct": round(progress_pct, 1),
            "gap_to_goal_pct": round(target_return_pct - current_return_pct, 2),
            "gap_to_goal_usd": round(target_value - current_value, 2),
            # Time tracking
            "timeframe_days": self.goal["timeframe_days"],
            "days_elapsed": round(days_elapsed, 1),
            "days_remaining": round(days_remaining, 1),
            "time_used_pct": round(time_used_pct, 1),
            "deadline": self.goal["deadline"],
            # Pace analysis
            "expected_return_at_current_pace": round(expected_return_at_pace, 2),
            "message": self._status_message(
                goal_achieved, on_pace, progress_pct,
                current_return_pct, target_return_pct, days_remaining,
            ),
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _status_message(
        self,
        achieved: bool,
        on_pace: bool,
        progress_pct: float,
        current_return_pct: float,
        target_return_pct: float,
        days_remaining: float,
    ) -> str:
        if achieved:
            return (
                f"GOAL ACHIEVED! Returned {current_return_pct:+.1f}% "
                f"(target was {target_return_pct:+.1f}%)."
            )
        if on_pace:
            return (
                f"On pace ({progress_pct:.0f}% of way to goal). "
                f"{days_remaining:.1f} days remaining."
            )
        return (
            f"Behind pace ({progress_pct:.0f}% of way to goal, "
            f"need {target_return_pct - current_return_pct:.1f}pp more). "
            f"{days_remaining:.1f} days remaining — consider adding positions."
        )

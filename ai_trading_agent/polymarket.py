"""
Polymarket API client for fetching prediction market data.
Uses the public Gamma API — no authentication required.

Documentation: https://docs.polymarket.com/

Note: Falls back to a curated list of demo markets when the live API is
unreachable (e.g., in sandboxed environments). The agent can still use
web_search to research any of the demo markets.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx


# ---------------------------------------------------------------------------
# Demo / fallback markets (used when live API is unreachable)
# ---------------------------------------------------------------------------
# These reflect realistic Polymarket-style markets; prices are illustrative.
DEMO_MARKETS: List[Dict[str, Any]] = [
    {
        "market_id": "demo_btc_100k_2025",
        "slug": "will-bitcoin-hit-100k-in-2025",
        "question": "Will Bitcoin reach $100,000 by end of 2025?",
        "category": "crypto",
        "end_date": "2025-12-31T23:59:00Z",
        "volume_total": 4_200_000,
        "volume_24h": 87_000,
        "liquidity": 320_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.74, 0.26],
        "outcome_prices": {"Yes": 0.74, "No": 0.26},
        "description": (
            "Resolves YES if Bitcoin (BTC) trades at or above $100,000 USD on any "
            "major exchange before December 31, 2025 23:59 UTC."
        ),
    },
    {
        "market_id": "demo_fed_cut_dec2025",
        "slug": "fed-rate-cut-december-2025",
        "question": "Will the Federal Reserve cut rates in December 2025?",
        "category": "economics",
        "end_date": "2025-12-18T22:00:00Z",
        "volume_total": 1_800_000,
        "volume_24h": 45_000,
        "liquidity": 150_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.38, 0.62],
        "outcome_prices": {"Yes": 0.38, "No": 0.62},
        "description": (
            "Resolves YES if the FOMC announces a federal funds rate reduction at its "
            "December 2025 meeting."
        ),
    },
    {
        "market_id": "demo_eth_5k_q1_2026",
        "slug": "ethereum-5000-q1-2026",
        "question": "Will Ethereum (ETH) reach $5,000 by end of Q1 2026?",
        "category": "crypto",
        "end_date": "2026-03-31T23:59:00Z",
        "volume_total": 920_000,
        "volume_24h": 22_000,
        "liquidity": 95_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.41, 0.59],
        "outcome_prices": {"Yes": 0.41, "No": 0.59},
        "description": (
            "Resolves YES if ETH trades at or above $5,000 on any major exchange "
            "before March 31, 2026 23:59 UTC."
        ),
    },
    {
        "market_id": "demo_sp500_6000_2025",
        "slug": "sp500-close-above-6000-2025",
        "question": "Will the S&P 500 close above 6,000 before end of 2025?",
        "category": "economics",
        "end_date": "2025-12-31T23:59:00Z",
        "volume_total": 680_000,
        "volume_24h": 18_000,
        "liquidity": 75_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.85, 0.15],
        "outcome_prices": {"Yes": 0.85, "No": 0.15},
        "description": (
            "Resolves YES if the S&P 500 index has a daily closing price above 6,000 "
            "at any point before December 31, 2025."
        ),
    },
    {
        "market_id": "demo_trump_approval_50",
        "slug": "trump-approval-above-50-2025",
        "question": "Will Trump's approval rating exceed 50% in 2025?",
        "category": "politics",
        "end_date": "2025-12-31T23:59:00Z",
        "volume_total": 2_100_000,
        "volume_24h": 55_000,
        "liquidity": 180_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.18, 0.82],
        "outcome_prices": {"Yes": 0.18, "No": 0.82},
        "description": (
            "Resolves YES if any major polling aggregate (RealClearPolitics, "
            "FiveThirtyEight) shows Trump's approval rating at or above 50% at any "
            "point in 2025."
        ),
    },
    {
        "market_id": "demo_ai_agi_2026",
        "slug": "agi-achieved-by-2026",
        "question": "Will any AI lab publicly claim to have achieved AGI by end of 2026?",
        "category": "science",
        "end_date": "2026-12-31T23:59:00Z",
        "volume_total": 340_000,
        "volume_24h": 9_000,
        "liquidity": 42_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.22, 0.78],
        "outcome_prices": {"Yes": 0.22, "No": 0.78},
        "description": (
            "Resolves YES if OpenAI, Google DeepMind, Anthropic, or another major AI "
            "lab makes a public statement claiming to have achieved artificial general "
            "intelligence before January 1, 2027."
        ),
    },
    {
        "market_id": "demo_recession_2025",
        "slug": "us-recession-2025",
        "question": "Will the US enter a recession in 2025?",
        "category": "economics",
        "end_date": "2026-01-31T23:59:00Z",
        "volume_total": 1_500_000,
        "volume_24h": 35_000,
        "liquidity": 130_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.29, 0.71],
        "outcome_prices": {"Yes": 0.29, "No": 0.71},
        "description": (
            "Resolves YES if the NBER officially declares a US recession with a start "
            "date in 2025."
        ),
    },
    {
        "market_id": "demo_sol_300_2025",
        "slug": "solana-300-2025",
        "question": "Will Solana (SOL) reach $300 by end of 2025?",
        "category": "crypto",
        "end_date": "2025-12-31T23:59:00Z",
        "volume_total": 580_000,
        "volume_24h": 14_000,
        "liquidity": 60_000,
        "outcomes": ["Yes", "No"],
        "prices": [0.55, 0.45],
        "outcome_prices": {"Yes": 0.55, "No": 0.45},
        "description": (
            "Resolves YES if SOL trades at or above $300 on any major exchange before "
            "December 31, 2025."
        ),
    },
]


class PolymarketClient:
    """Thin wrapper around the Polymarket Gamma REST API."""

    GAMMA_URL = "https://gamma-api.polymarket.com"

    def __init__(self, timeout: float = 15.0):
        self._http = httpx.Client(timeout=timeout, follow_redirects=True)
        self._use_demo = False  # flips to True on first API failure

    # ------------------------------------------------------------------
    # Market listing
    # ------------------------------------------------------------------

    def get_markets(
        self,
        category: Optional[str] = None,
        limit: int = 20,
        min_volume: float = 1000.0,
    ) -> List[Dict[str, Any]]:
        """
        Fetch active prediction markets sorted by 24-hour volume.

        Returns a simplified list of dicts ready for Claude to process.
        """
        params: Dict[str, Any] = {
            "active": "true",
            "closed": "false",
            "limit": min(limit, 100),
            "order": "volume24hr",
            "ascending": "false",
        }
        if category:
            params["tag"] = category

        if self._use_demo:
            return self._demo_markets(category=category, limit=limit)

        try:
            resp = self._http.get(f"{self.GAMMA_URL}/markets", params=params)
            resp.raise_for_status()
            raw: List[Dict] = resp.json()
        except httpx.HTTPError:
            # Live API unreachable — switch to demo mode permanently for this session
            self._use_demo = True
            return self._demo_markets(category=category, limit=limit)

        results: List[Dict] = []
        for m in raw:
            if not m.get("active") or m.get("closed"):
                continue

            # Skip low-volume / low-liquidity markets
            volume_24h = float(m.get("volume24hr") or 0)
            liquidity = float(m.get("liquidity") or 0)
            if volume_24h < min_volume and liquidity < min_volume:
                continue

            outcomes = m.get("outcomes", [])
            prices_raw = m.get("outcomePrices", [])

            # outcomePrices is a JSON-encoded string or a list
            if isinstance(prices_raw, str):
                import json as _json
                try:
                    prices_raw = _json.loads(prices_raw)
                except Exception:
                    prices_raw = []

            prices = [round(float(p), 4) for p in prices_raw] if prices_raw else []

            # Build outcome → price map for readability
            outcome_map = {}
            if outcomes and prices and len(outcomes) == len(prices):
                outcome_map = dict(zip(outcomes, prices))

            results.append(
                {
                    "market_id": m.get("conditionId") or m.get("id"),
                    "slug": m.get("slug"),
                    "question": m.get("question"),
                    "category": m.get("category") or m.get("groupItemTitle"),
                    "end_date": m.get("endDate"),
                    "volume_total": round(float(m.get("volume") or 0), 0),
                    "volume_24h": round(volume_24h, 0),
                    "liquidity": round(liquidity, 0),
                    "outcomes": outcomes,
                    "prices": prices,
                    "outcome_prices": outcome_map,  # e.g. {"Yes": 0.62, "No": 0.38}
                    "description": (m.get("description") or "")[:300],
                }
            )

        return results[:limit]

    # ------------------------------------------------------------------
    # Market detail
    # ------------------------------------------------------------------

    def get_market_details(self, market_id: str) -> Dict[str, Any]:
        """
        Get detailed information about a single market by conditionId or slug.
        Falls back to demo data when the live API is unreachable.
        """
        if self._use_demo:
            return self._demo_market_detail(market_id)

        try:
            # Try direct lookup first
            resp = self._http.get(f"{self.GAMMA_URL}/markets/{market_id}")
            if resp.status_code == 200:
                return self._format_market(resp.json())

            # Fall back to search by conditionId
            resp = self._http.get(
                f"{self.GAMMA_URL}/markets",
                params={"conditionId": market_id},
            )
            resp.raise_for_status()
            data = resp.json()
            if data:
                m = data[0] if isinstance(data, list) else data
                return self._format_market(m)
            return {"error": "Market not found", "market_id": market_id}

        except httpx.HTTPError:
            self._use_demo = True
            return self._demo_market_detail(market_id)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _format_market(self, m: Dict) -> Dict[str, Any]:
        outcomes = m.get("outcomes", [])
        prices_raw = m.get("outcomePrices", [])

        if isinstance(prices_raw, str):
            import json as _json
            try:
                prices_raw = _json.loads(prices_raw)
            except Exception:
                prices_raw = []

        prices = [round(float(p), 4) for p in prices_raw] if prices_raw else []
        outcome_map = {}
        if outcomes and prices and len(outcomes) == len(prices):
            outcome_map = dict(zip(outcomes, prices))

        return {
            "market_id": m.get("conditionId") or m.get("id"),
            "question": m.get("question"),
            "category": m.get("category"),
            "description": (m.get("description") or "")[:600],
            "end_date": m.get("endDate"),
            "resolution_source": m.get("resolutionSource"),
            "outcomes": outcomes,
            "prices": prices,
            "outcome_prices": outcome_map,
            "volume_total": round(float(m.get("volume") or 0), 0),
            "volume_24h": round(float(m.get("volume24hr") or 0), 0),
            "liquidity": round(float(m.get("liquidity") or 0), 0),
            "active": m.get("active"),
            "closed": m.get("closed"),
            "new": m.get("new"),
            "featured": m.get("featured"),
        }

    # ------------------------------------------------------------------
    # Demo / fallback helpers
    # ------------------------------------------------------------------

    def _demo_markets(
        self,
        category: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Return curated demo markets (used when live API is unreachable)."""
        markets = DEMO_MARKETS
        if category:
            cat_lower = category.lower()
            markets = [m for m in markets if cat_lower in (m.get("category") or "").lower()]
        result = markets[:limit]
        if not result:
            result = DEMO_MARKETS[:limit]  # ignore category filter if no match
        # Attach a notice so the agent knows it's demo data
        tagged = []
        for m in result:
            entry = dict(m)
            entry["data_source"] = "demo (live API unavailable — prices are illustrative)"
            tagged.append(entry)
        return tagged

    def _demo_market_detail(self, market_id: str) -> Dict[str, Any]:
        """Return detail for a specific demo market."""
        for m in DEMO_MARKETS:
            if m["market_id"] == market_id or m.get("slug") == market_id:
                detail = dict(m)
                detail["data_source"] = "demo (live API unavailable — prices are illustrative)"
                detail["resolution_source"] = "Multiple major data sources"
                return detail
        # If not found in demo list, return a generic placeholder
        return {
            "market_id": market_id,
            "question": f"Market {market_id}",
            "data_source": "demo",
            "error": f"Market '{market_id}' not found in demo dataset.",
        }

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "PolymarketClient":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

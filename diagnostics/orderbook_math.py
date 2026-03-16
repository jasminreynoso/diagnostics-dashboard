"""Order book math helpers for diagnostics.

All prices are in cents; USD values are derived via price_cents / 100.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from diagnostics.models import OrderBookLevel, OrderBookSnapshot


def _best_bid(levels: List[OrderBookLevel]) -> Optional[int]:
    if not levels:
        return None
    return max(level.price_cents for level in levels)


def _best_ask_from_bids(levels: List[OrderBookLevel]) -> Optional[int]:
    best_bid = _best_bid(levels)
    if best_bid is None:
        return None
    return 100 - best_bid


def derive_best_bid_ask_mid_spread(snapshot: OrderBookSnapshot) -> Dict[str, Optional[float]]:
    """Return best bid/ask/mid/spread for YES and NO sides."""
    best_yes_bid = _best_bid(snapshot.yes_bids)
    best_no_bid = _best_bid(snapshot.no_bids)
    best_yes_ask = _best_ask_from_bids(snapshot.no_bids)
    best_no_ask = _best_ask_from_bids(snapshot.yes_bids)

    mid_yes = None
    spread_yes = None
    if best_yes_bid is not None and best_yes_ask is not None:
        mid_yes = (best_yes_bid + best_yes_ask) / 2.0
        spread_yes = float(best_yes_ask - best_yes_bid)

    mid_no = None
    spread_no = None
    if best_no_bid is not None and best_no_ask is not None:
        mid_no = (best_no_bid + best_no_ask) / 2.0
        spread_no = float(best_no_ask - best_no_bid)

    return {
        "best_yes_bid": float(best_yes_bid) if best_yes_bid is not None else None,
        "best_yes_ask": float(best_yes_ask) if best_yes_ask is not None else None,
        "best_no_bid": float(best_no_bid) if best_no_bid is not None else None,
        "best_no_ask": float(best_no_ask) if best_no_ask is not None else None,
        "mid_yes": mid_yes,
        "spread_yes": spread_yes,
        "mid_no": mid_no,
        "spread_no": spread_no,
    }


def _yes_asks(snapshot: OrderBookSnapshot) -> List[OrderBookLevel]:
    asks = [
        OrderBookLevel(price_cents=100 - level.price_cents, qty=level.qty)
        for level in snapshot.no_bids
    ]
    return sorted(asks, key=lambda level: level.price_cents)


def _no_asks(snapshot: OrderBookSnapshot) -> List[OrderBookLevel]:
    asks = [
        OrderBookLevel(price_cents=100 - level.price_cents, qty=level.qty)
        for level in snapshot.yes_bids
    ]
    return sorted(asks, key=lambda level: level.price_cents)


def _asks_for_side(snapshot: OrderBookSnapshot, side: str) -> List[OrderBookLevel]:
    return _yes_asks(snapshot) if side.upper() == "YES" else _no_asks(snapshot)


def compute_depth_top3_usd(snapshot: OrderBookSnapshot, side: str) -> float:
    """Compute USD notional at top 3 levels for the relevant ask ladder."""
    asks = _asks_for_side(snapshot, side)
    top3 = asks[:3]
    return float(sum((level.price_cents / 100.0) * level.qty for level in top3))


def compute_depth_band_usd(
    snapshot: OrderBookSnapshot, side: str, band_cents: int
) -> float:
    """Compute USD notional within band around mid on the relevant ask ladder."""
    metrics = derive_best_bid_ask_mid_spread(snapshot)
    mid = metrics["mid_yes"] if side.upper() == "YES" else metrics["mid_no"]
    if mid is None:
        return 0.0
    asks = _asks_for_side(snapshot, side)
    qty = sum(level.qty for level in asks if level.price_cents <= mid + band_cents)
    return float(qty * (mid / 100.0))


def simulate_fill_avg_price(
    snapshot: OrderBookSnapshot, side: str, target_qty: float
) -> Optional[float]:
    """Return average fill price in cents for a buy order on the relevant ask ladder."""
    if target_qty <= 0:
        return None
    asks = _asks_for_side(snapshot, side)
    if not asks:
        return None
    filled = 0.0
    cost = 0.0
    for level in asks:
        if filled >= target_qty:
            break
        take = min(level.qty, target_qty - filled)
        filled += take
        cost += take * level.price_cents
    if filled <= 0:
        return None
    return cost / filled

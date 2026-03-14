"""
Growth Analysis
---------------
Follower growth tracking — daily and 30-day trends.
"""

from __future__ import annotations
import logging
from dataclasses import dataclass

from database import db_manager

logger = logging.getLogger(__name__)


@dataclass
class GrowthReport:
    platform: str
    current_followers: int
    previous_followers: int
    follower_growth: int            # absolute change
    follower_growth_rate: float     # percentage change
    trend_30d: str                  # "up" | "down" | "flat"
    weekly_avg_growth: float        # avg weekly gain over last 30 d


def compute_growth(platform: str, current_followers: int) -> GrowthReport:
    yesterday_row = db_manager.get_account_yesterday(platform)
    previous = yesterday_row["followers"] if yesterday_row else current_followers

    growth = current_followers - previous
    rate = growth / max(previous, 1)

    # 30-day trend
    history = db_manager.get_30day_metrics(platform)
    trend = _classify_trend(history)
    weekly_avg = _weekly_avg(history)

    return GrowthReport(
        platform=platform,
        current_followers=current_followers,
        previous_followers=previous,
        follower_growth=growth,
        follower_growth_rate=round(rate, 4),
        trend_30d=trend,
        weekly_avg_growth=weekly_avg,
    )


def _classify_trend(history: list) -> str:
    if len(history) < 7:
        return "insufficient data"
    growths = [row["follower_growth"] for row in history[-7:]]
    avg = sum(growths) / len(growths)
    if avg > 50:
        return "up"
    if avg < -50:
        return "down"
    return "flat"


def _weekly_avg(history: list) -> float:
    if not history:
        return 0.0
    total = sum(row["follower_growth"] for row in history)
    weeks = max(len(history) / 7, 1)
    return round(total / weeks, 1)

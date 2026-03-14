"""
Engagement Calculator
---------------------
Computes per-post and per-platform engagement metrics.
"""

from __future__ import annotations
import logging
from dataclasses import dataclass

from collector.base_collector import PostSnapshot

logger = logging.getLogger(__name__)


@dataclass
class PostMetrics:
    post: PostSnapshot
    engagement_rate: float       # (likes + comments + shares) / views
    weighted_score: float        # engagement_rate * log(views+1) — balances reach


def calculate_engagement_rate(views: int, likes: int,
                               comments: int, shares: int) -> float:
    """Core formula: (likes + comments + shares) / views."""
    views = max(views, 1)
    return round((likes + comments + shares) / views, 4)


def score_posts(posts: list[PostSnapshot]) -> list[PostMetrics]:
    """
    Attach engagement_rate and a weighted_score to every post.
    The weighted_score promotes posts with high engagement AND high reach.
    """
    import math

    scored: list[PostMetrics] = []
    for p in posts:
        er = calculate_engagement_rate(p.views, p.likes, p.comments, p.shares)
        weight = er * math.log1p(p.views)
        scored.append(PostMetrics(post=p, engagement_rate=er, weighted_score=weight))

    scored.sort(key=lambda m: m.weighted_score, reverse=True)
    return scored


def platform_avg_engagement(posts: list[PostSnapshot]) -> float:
    """Average engagement rate across a list of posts from one platform."""
    if not posts:
        return 0.0
    rates = [calculate_engagement_rate(p.views, p.likes, p.comments, p.shares)
             for p in posts]
    return round(sum(rates) / len(rates), 4)


def detect_spikes(posts: list[PostSnapshot], threshold_multiplier: float = 2.5) -> list[PostSnapshot]:
    """
    Return posts whose engagement_rate is > threshold_multiplier × platform average.
    These are 'viral' or unusually high-performing posts worth highlighting.
    """
    if len(posts) < 2:
        return []
    avg = platform_avg_engagement(posts)
    spikes = [
        p for p in posts
        if calculate_engagement_rate(p.views, p.likes, p.comments, p.shares)
           > avg * threshold_multiplier
    ]
    return spikes

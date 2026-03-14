"""
Trend Detection
---------------
Identify best/worst posts, top content categories, and platform rankings
across today's collected data.
"""

from __future__ import annotations
import logging
from collections import Counter

from collector.base_collector import PostSnapshot
from analytics.engagement_calculator import score_posts, PostMetrics

logger = logging.getLogger(__name__)


def find_best_post(all_posts: list[PostSnapshot]) -> PostMetrics | None:
    if not all_posts:
        return None
    return score_posts(all_posts)[0]


def find_worst_post(all_posts: list[PostSnapshot]) -> PostMetrics | None:
    if not all_posts:
        return None
    return score_posts(all_posts)[-1]


def top_content_topic(all_posts: list[PostSnapshot]) -> str:
    """Return the most common topic among today's posts."""
    topics = [p.topic for p in all_posts if p.topic]
    if not topics:
        return "N/A"
    return Counter(topics).most_common(1)[0][0]


def top_content_type(all_posts: list[PostSnapshot]) -> str:
    types = [p.content_type for p in all_posts if p.content_type]
    if not types:
        return "N/A"
    return Counter(types).most_common(1)[0][0]


def platform_rankings(platform_metrics: dict[str, float]) -> list[tuple[str, float]]:
    """
    Rank platforms by average engagement rate.
    Input:  {platform: avg_engagement_rate}
    Output: sorted list of (platform, rate) descending
    """
    return sorted(platform_metrics.items(), key=lambda x: x[1], reverse=True)

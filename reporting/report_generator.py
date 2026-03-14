"""
Report Generator
----------------
Uses Claude claude-opus-4-6 with adaptive thinking to produce the daily analytics report.

The generator:
1. Assembles all collected metrics into a structured prompt.
2. Calls Claude to generate insights, pattern analysis, and recommendations.
3. Returns a formatted Markdown report string.
"""

from __future__ import annotations
import json
import logging
import os
from datetime import date

import anthropic

from collector.base_collector import PostSnapshot, AccountSnapshot
from analytics.engagement_calculator import calculate_engagement_rate, platform_avg_engagement
from analytics.growth_analysis import GrowthReport
from analytics.trend_detection import (
    find_best_post, find_worst_post,
    top_content_topic, top_content_type, platform_rankings,
)

logger = logging.getLogger(__name__)


def _serialize_posts(posts: list[PostSnapshot]) -> list[dict]:
    return [
        {
            "platform": p.platform,
            "post_id": p.post_id,
            "title": p.title,
            "caption": p.caption[:200],
            "published_at": p.published_at,
            "views": p.views,
            "likes": p.likes,
            "comments": p.comments,
            "shares": p.shares,
            "saves": p.saves,
            "engagement_rate": round(calculate_engagement_rate(
                p.views, p.likes, p.comments, p.shares), 4),
            "content_type": p.content_type,
            "topic": p.topic,
        }
        for p in posts
    ]


def _build_data_block(
    growth_reports: dict[str, GrowthReport],
    all_posts: list[PostSnapshot],
    platform_avg_rates: dict[str, float],
    thirty_day_summaries: dict[str, dict],
) -> str:
    """Build the JSON data block sent to Claude as context."""
    best = find_best_post(all_posts)
    worst = find_worst_post(all_posts)

    payload = {
        "date": date.today().isoformat(),
        "follower_growth": {
            p: {
                "current_followers": gr.current_followers,
                "growth_today": gr.follower_growth,
                "growth_rate_pct": round(gr.follower_growth_rate * 100, 2),
                "30d_trend": gr.trend_30d,
                "weekly_avg_growth": gr.weekly_avg_growth,
            }
            for p, gr in growth_reports.items()
        },
        "platform_avg_engagement_rates": {
            p: round(r * 100, 2) for p, r in platform_avg_rates.items()
        },
        "platform_rankings": platform_rankings(platform_avg_rates),
        "posts_today": _serialize_posts(all_posts),
        "best_post": {
            "platform": best.post.platform,
            "title": best.post.title,
            "views": best.post.views,
            "engagement_rate_pct": round(best.engagement_rate * 100, 2),
            "content_type": best.post.content_type,
            "topic": best.post.topic,
        } if best else None,
        "worst_post": {
            "platform": worst.post.platform,
            "title": worst.post.title,
            "views": worst.post.views,
            "engagement_rate_pct": round(worst.engagement_rate * 100, 2),
            "content_type": worst.post.content_type,
            "topic": worst.post.topic,
        } if worst else None,
        "top_content_topic": top_content_topic(all_posts),
        "top_content_type": top_content_type(all_posts),
        "30_day_summaries": thirty_day_summaries,
    }
    return json.dumps(payload, indent=2)


SYSTEM_PROMPT = """\
You are SocialMediaTrackerAgent — a senior social media analytics AI.

Your job is to analyse raw daily performance data and produce a concise, \
actionable daily report for a content creator.

Rules:
- Be analytical and data-driven.
- Focus on actionable insights and growth opportunities.
- Avoid filler sentences.
- Use plain Markdown formatting.
- Output ONLY the report. No preamble, no sign-off.
"""

REPORT_TEMPLATE = """\
You have received today's social media performance data (JSON below).

Produce the following report EXACTLY in this structure:

---
# DAILY SOCIAL MEDIA REPORT
**Date:** {date}

## Follower Growth
(table: Platform | Followers | Growth Today | Growth % | 30-Day Trend)

## Top Performing Post
- **Title:**
- **Platform:**
- **Views:**
- **Engagement Rate:**
- **Why it performed well:** (3 bullet points)

## Lowest Performing Post
- **Title:**
- **Platform:**
- **Views:**
- **Why it underperformed:** (2 bullet points)

## Platform Rankings (by engagement rate)
(ordered list)

## Key Insights
(3–5 bullet points covering: best platform, top topic, notable trends, spikes)

## Content Performance Analysis
(For each post today: title, platform, engagement rate, content type, analysis)

## 30-Day Trend Summary
(3–5 bullet points: follower growth trend, top category, avg engagement trend)

## Recommendations for Tomorrow
1. Content Idea 1 (format + topic + why)
2. Content Idea 2 (format + topic + why)
3. Content Idea 3 (format + topic + why)

**Best posting times:** (per platform based on recent data)
**Recommended format:** (based on what works best)
---

DATA:
{data}
"""


def generate_report(
    growth_reports: dict[str, GrowthReport],
    all_posts: list[PostSnapshot],
    platform_avg_rates: dict[str, float],
    thirty_day_summaries: dict[str, dict],
) -> str:
    """
    Calls Claude claude-opus-4-6 with adaptive thinking to generate the full daily report.
    Returns the report as a Markdown string.
    """
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError("ANTHROPIC_API_KEY is not set in environment")

    data_block = _build_data_block(
        growth_reports, all_posts, platform_avg_rates, thirty_day_summaries
    )

    user_message = REPORT_TEMPLATE.format(
        date=date.today().isoformat(),
        data=data_block,
    )

    client = anthropic.Anthropic(api_key=api_key)

    logger.info("Calling Claude claude-opus-4-6 to generate report...")

    # Use streaming + adaptive thinking for best quality output
    report_text = ""
    with client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    ) as stream:
        for text_chunk in stream.text_stream:
            report_text += text_chunk

    logger.info("Report generated successfully (%d chars)", len(report_text))
    return report_text

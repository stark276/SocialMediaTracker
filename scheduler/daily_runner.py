"""
Daily Runner
------------
Orchestrates the full daily pipeline:

  1. Collect data from every platform
  2. Persist raw metrics to SQLite
  3. Run analytics (engagement, growth, trends)
  4. Generate AI report via Claude
  5. Save report to disk and database
"""

from __future__ import annotations
import logging
from datetime import date
from pathlib import Path

from collector.youtube_collector   import YouTubeCollector
from collector.instagram_collector import InstagramCollector
from collector.tiktok_collector    import TikTokCollector
from collector.twitter_collector   import TwitterCollector
from collector.linkedin_collector  import LinkedInCollector
from collector.base_collector      import PostSnapshot

from analytics.engagement_calculator import platform_avg_engagement, score_posts
from analytics.growth_analysis       import compute_growth, GrowthReport
from analytics.trend_detection       import find_best_post, find_worst_post

from reporting.report_generator import generate_report

from database import db_manager

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).parent.parent / "reports"


def _build_thirty_day_summaries(platforms: list[str]) -> dict[str, dict]:
    summaries = {}
    for platform in platforms:
        rows = db_manager.get_30day_metrics(platform)
        if not rows:
            summaries[platform] = {}
            continue
        total_growth = sum(r["follower_growth"] for r in rows)
        avg_engagement = sum(r["avg_engagement_rate"] for r in rows) / len(rows)
        summaries[platform] = {
            "days_tracked": len(rows),
            "total_follower_growth_30d": total_growth,
            "avg_engagement_rate_30d": round(avg_engagement, 4),
        }
    return summaries


def run() -> str:
    """Execute the full daily pipeline. Returns the generated report string."""
    today = date.today().isoformat()
    logger.info("=== SocialMediaTrackerAgent — daily run %s ===", today)

    # ── 1. Initialise DB ────────────────────────────────────────────────
    db_manager.init_db()

    # ── 2. Collect data ─────────────────────────────────────────────────
    # demo_mode=True uses synthetic data; set to False + configure .env for live
    collectors = [
        YouTubeCollector(demo_mode=True),
        InstagramCollector(demo_mode=True),
        TikTokCollector(demo_mode=True),
        TwitterCollector(demo_mode=True),
        LinkedInCollector(demo_mode=True),
    ]

    all_posts: list[PostSnapshot] = []
    platform_posts: dict[str, list[PostSnapshot]] = {}

    for collector in collectors:
        platform = collector.platform
        try:
            account, posts = collector.collect()

            # Persist account snapshot
            db_manager.upsert_account(
                platform=platform,
                username=account.username,
                followers=account.followers,
                following=account.following,
                profile_views=account.profile_views,
            )

            # Persist posts
            for p in posts:
                db_manager.upsert_post(
                    platform=p.platform,
                    post_id=p.post_id,
                    title=p.title,
                    caption=p.caption,
                    post_url=p.post_url,
                    published_at=p.published_at,
                    views=p.views,
                    likes=p.likes,
                    comments=p.comments,
                    shares=p.shares,
                    saves=p.saves,
                    content_type=p.content_type,
                    topic=p.topic,
                )

            platform_posts[platform] = posts
            all_posts.extend(posts)
            logger.info("[%s] collected %d post(s), %d followers",
                        platform, len(posts), account.followers)

        except Exception as exc:
            logger.error("[%s] collection failed: %s", platform, exc)
            platform_posts.setdefault(platform, [])

    # ── 3. Analytics ─────────────────────────────────────────────────────
    growth_reports: dict[str, GrowthReport] = {}
    platform_avg_rates: dict[str, float] = {}

    for platform, posts in platform_posts.items():
        # Reload from DB to get follower count we just saved
        acct_rows = db_manager.get_account_yesterday(platform)
        current_row = None
        with db_manager.get_connection() as conn:
            current_row = conn.execute(
                "SELECT * FROM accounts WHERE platform=? AND recorded_at=?",
                (platform, today)
            ).fetchone()

        current_followers = current_row["followers"] if current_row else 0
        gr = compute_growth(platform, current_followers)
        growth_reports[platform] = gr

        avg_rate = platform_avg_engagement(posts)
        platform_avg_rates[platform] = avg_rate

        # Find best/worst posts for this platform
        scored = score_posts(posts)
        best_id  = scored[0].post.post_id if scored else ""
        worst_id = scored[-1].post.post_id if scored else ""

        db_manager.upsert_daily_metrics(
            platform=platform,
            metric_date=today,
            total_followers=gr.current_followers,
            follower_growth=gr.follower_growth,
            follower_growth_rate=gr.follower_growth_rate,
            avg_engagement_rate=avg_rate,
            total_posts=len(posts),
            total_views=sum(p.views for p in posts),
            best_post_id=best_id,
            worst_post_id=worst_id,
        )

    # ── 4. 30-day summaries ──────────────────────────────────────────────
    thirty_day = _build_thirty_day_summaries(list(platform_posts.keys()))

    # ── 5. Generate AI report ────────────────────────────────────────────
    if not all_posts:
        logger.warning("No posts collected today — skipping AI report generation")
        return "No posts collected today."

    report_md = generate_report(
        growth_reports=growth_reports,
        all_posts=all_posts,
        platform_avg_rates=platform_avg_rates,
        thirty_day_summaries=thirty_day,
    )

    # ── 6. Save report ───────────────────────────────────────────────────
    REPORTS_DIR.mkdir(exist_ok=True)
    report_path = REPORTS_DIR / f"report_{today}.md"
    report_path.write_text(report_md, encoding="utf-8")
    logger.info("Report saved → %s", report_path)

    db_manager.save_report(today, report_md)

    return report_md

"""
Database Manager — SQLite storage for all social media metrics.
Tables: accounts, posts, daily_metrics, reports
"""

import sqlite3
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "data" / "tracker.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    """Create all tables if they do not exist."""
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                platform    TEXT NOT NULL,
                username    TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                followers   INTEGER DEFAULT 0,
                following   INTEGER DEFAULT 0,
                profile_views INTEGER DEFAULT 0,
                UNIQUE(platform, recorded_at)
            );

            CREATE TABLE IF NOT EXISTS posts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                platform     TEXT NOT NULL,
                post_id      TEXT NOT NULL,
                title        TEXT,
                caption      TEXT,
                post_url     TEXT,
                published_at TEXT,
                recorded_at  TEXT NOT NULL,
                views        INTEGER DEFAULT 0,
                likes        INTEGER DEFAULT 0,
                comments     INTEGER DEFAULT 0,
                shares       INTEGER DEFAULT 0,
                saves        INTEGER DEFAULT 0,
                engagement_rate REAL DEFAULT 0.0,
                content_type TEXT,
                topic        TEXT,
                UNIQUE(platform, post_id, recorded_at)
            );

            CREATE TABLE IF NOT EXISTS daily_metrics (
                id                      INTEGER PRIMARY KEY AUTOINCREMENT,
                platform                TEXT NOT NULL,
                metric_date             TEXT NOT NULL,
                total_followers         INTEGER DEFAULT 0,
                follower_growth         INTEGER DEFAULT 0,
                follower_growth_rate    REAL DEFAULT 0.0,
                avg_engagement_rate     REAL DEFAULT 0.0,
                total_posts             INTEGER DEFAULT 0,
                total_views             INTEGER DEFAULT 0,
                best_post_id            TEXT,
                worst_post_id           TEXT,
                UNIQUE(platform, metric_date)
            );

            CREATE TABLE IF NOT EXISTS reports (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date TEXT NOT NULL UNIQUE,
                content     TEXT NOT NULL,
                created_at  TEXT NOT NULL
            );
        """)
    logger.info("Database initialised at %s", DB_PATH)


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------

def upsert_account(platform: str, username: str, followers: int,
                   following: int = 0, profile_views: int = 0,
                   recorded_at: str | None = None) -> None:
    recorded_at = recorded_at or date.today().isoformat()
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO accounts (platform, username, recorded_at, followers, following, profile_views)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform, recorded_at) DO UPDATE SET
                followers = excluded.followers,
                following = excluded.following,
                profile_views = excluded.profile_views
        """, (platform, username, recorded_at, followers, following, profile_views))


def upsert_post(platform: str, post_id: str, title: str, caption: str,
                post_url: str, published_at: str,
                views: int, likes: int, comments: int, shares: int, saves: int,
                content_type: str = "", topic: str = "",
                recorded_at: str | None = None) -> None:
    recorded_at = recorded_at or date.today().isoformat()
    views = max(views, 1)  # prevent division by zero
    engagement_rate = (likes + comments + shares) / views
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO posts (platform, post_id, title, caption, post_url,
                published_at, recorded_at, views, likes, comments, shares, saves,
                engagement_rate, content_type, topic)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform, post_id, recorded_at) DO UPDATE SET
                views = excluded.views, likes = excluded.likes,
                comments = excluded.comments, shares = excluded.shares,
                saves = excluded.saves, engagement_rate = excluded.engagement_rate,
                content_type = excluded.content_type, topic = excluded.topic
        """, (platform, post_id, title, caption, post_url, published_at,
              recorded_at, views, likes, comments, shares, saves,
              round(engagement_rate, 4), content_type, topic))


def upsert_daily_metrics(platform: str, metric_date: str,
                         total_followers: int, follower_growth: int,
                         follower_growth_rate: float, avg_engagement_rate: float,
                         total_posts: int, total_views: int,
                         best_post_id: str, worst_post_id: str) -> None:
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO daily_metrics (platform, metric_date, total_followers,
                follower_growth, follower_growth_rate, avg_engagement_rate,
                total_posts, total_views, best_post_id, worst_post_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform, metric_date) DO UPDATE SET
                total_followers = excluded.total_followers,
                follower_growth = excluded.follower_growth,
                follower_growth_rate = excluded.follower_growth_rate,
                avg_engagement_rate = excluded.avg_engagement_rate,
                total_posts = excluded.total_posts,
                total_views = excluded.total_views,
                best_post_id = excluded.best_post_id,
                worst_post_id = excluded.worst_post_id
        """, (platform, metric_date, total_followers, follower_growth,
              round(follower_growth_rate, 4), round(avg_engagement_rate, 4),
              total_posts, total_views, best_post_id, worst_post_id))


def save_report(report_date: str, content: str) -> None:
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO reports (report_date, content, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(report_date) DO UPDATE SET
                content = excluded.content,
                created_at = excluded.created_at
        """, (report_date, content, datetime.now().isoformat()))


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------

def get_account_yesterday(platform: str) -> sqlite3.Row | None:
    """Fetch the most recent prior-day follower count for growth calculation."""
    with get_connection() as conn:
        row = conn.execute("""
            SELECT * FROM accounts
            WHERE platform = ?
              AND recorded_at < date('now')
            ORDER BY recorded_at DESC
            LIMIT 1
        """, (platform,)).fetchone()
    return row


def get_posts_today(platform: str, today: str | None = None) -> list[sqlite3.Row]:
    today = today or date.today().isoformat()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM posts
            WHERE platform = ? AND recorded_at = ?
            ORDER BY engagement_rate DESC
        """, (platform, today)).fetchall()
    return rows


def get_30day_metrics(platform: str) -> list[sqlite3.Row]:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM daily_metrics
            WHERE platform = ?
              AND metric_date >= date('now', '-30 days')
            ORDER BY metric_date ASC
        """, (platform,)).fetchall()
    return rows


def get_all_posts_today(today: str | None = None) -> list[sqlite3.Row]:
    today = today or date.today().isoformat()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM posts WHERE recorded_at = ?
            ORDER BY engagement_rate DESC
        """, (today,)).fetchall()
    return rows

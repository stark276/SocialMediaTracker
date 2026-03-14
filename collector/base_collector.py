"""
Base Collector — abstract interface every platform collector must implement.

Each platform subclass can be backed by:
  - An official API (YouTube Data API, Twitter API v2, etc.)
  - A third-party analytics service (Sprout Social, Keyhole, etc.)
  - Web scraping via Playwright / Selenium
  - The DEMO mode below that generates realistic synthetic data for testing
"""

from __future__ import annotations
import logging
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta, date
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class AccountSnapshot:
    platform: str
    username: str
    followers: int
    following: int = 0
    profile_views: int = 0
    recorded_at: str = field(default_factory=lambda: date.today().isoformat())


@dataclass
class PostSnapshot:
    platform: str
    post_id: str
    title: str
    caption: str
    post_url: str
    published_at: str
    views: int
    likes: int
    comments: int
    shares: int
    saves: int = 0
    content_type: str = ""   # e.g. tutorial, educational, storytelling
    topic: str = ""          # e.g. productivity, tech, health
    recorded_at: str = field(default_factory=lambda: date.today().isoformat())


class BaseCollector(ABC):
    """Abstract base for all platform collectors."""

    platform: str = "unknown"

    def __init__(self, demo_mode: bool = False):
        self.demo_mode = demo_mode

    def collect(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        """
        Entry point called by the scheduler.
        Returns (account_snapshot, list_of_recent_posts).
        """
        if self.demo_mode:
            logger.info("[%s] Running in DEMO mode", self.platform)
            return self._generate_demo_data()
        try:
            return self._fetch_live_data()
        except Exception as exc:
            logger.error("[%s] Live fetch failed: %s — falling back to demo data",
                         self.platform, exc)
            return self._generate_demo_data()

    @abstractmethod
    def _fetch_live_data(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        """Override with real API / scraping logic."""

    # ------------------------------------------------------------------
    # Demo data generator — realistic synthetic metrics for testing
    # ------------------------------------------------------------------

    def _generate_demo_data(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        rng = random.Random(int(datetime.now().strftime("%Y%m%d")) + hash(self.platform))

        follower_ranges = {
            "tiktok":    (25_000, 120_000),
            "youtube":   (8_000,  50_000),
            "instagram": (15_000, 80_000),
            "twitter":   (5_000,  30_000),
            "linkedin":  (3_000,  20_000),
        }
        lo, hi = follower_ranges.get(self.platform, (10_000, 50_000))
        followers = rng.randint(lo, hi)

        account = AccountSnapshot(
            platform=self.platform,
            username=f"demo_{self.platform}_user",
            followers=followers,
            following=rng.randint(500, 2000),
            profile_views=rng.randint(200, 5000),
        )

        posts = self._generate_demo_posts(rng, followers)
        return account, posts

    def _generate_demo_posts(self, rng: random.Random, followers: int) -> list[PostSnapshot]:
        topics = [
            ("Daily Productivity Tip", "educational", "productivity"),
            ("Behind the Scenes Studio Tour", "storytelling", "lifestyle"),
            ("3 Mistakes Every Beginner Makes", "tutorial", "education"),
            ("Industry News Breakdown", "informational", "news"),
            ("Day in My Life as a Creator", "storytelling", "lifestyle"),
            ("How I Grew to 100k Followers", "tutorial", "growth"),
            ("Surprising Facts About AI", "educational", "technology"),
            ("Morning Routine That Changed My Life", "storytelling", "health"),
        ]

        posts = []
        num_posts = rng.randint(1, 3)
        for i in range(num_posts):
            title, ctype, topic = rng.choice(topics)
            views = rng.randint(1_000, max(2_000, followers // 2))
            like_rate = rng.uniform(0.03, 0.12)
            likes = int(views * like_rate)
            comments = int(views * rng.uniform(0.005, 0.03))
            shares = int(views * rng.uniform(0.005, 0.02))
            saves = int(views * rng.uniform(0.01, 0.05))

            pub_offset = timedelta(hours=rng.randint(1, 20))
            published_at = (datetime.now() - pub_offset).isoformat()

            posts.append(PostSnapshot(
                platform=self.platform,
                post_id=f"{self.platform}_{date.today().isoformat()}_{i}",
                title=title,
                caption=f"{title} — posted on {self.platform.capitalize()}",
                post_url=f"https://{self.platform}.com/demo/post/{i}",
                published_at=published_at,
                views=views,
                likes=likes,
                comments=comments,
                shares=shares,
                saves=saves,
                content_type=ctype,
                topic=topic,
            ))
        return posts

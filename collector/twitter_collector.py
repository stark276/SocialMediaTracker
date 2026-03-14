"""
X (Twitter) Collector
---------------------
Live mode uses the Twitter API v2 with a Bearer Token.

Set in .env:
  TWITTER_BEARER_TOKEN=<token>
  TWITTER_USERNAME=<handle-without-@>

Docs: https://developer.twitter.com/en/docs/twitter-api

Install extras:
  pip install tweepy
"""

import logging
import os
from datetime import datetime, timedelta, timezone

from collector.base_collector import BaseCollector, AccountSnapshot, PostSnapshot

logger = logging.getLogger(__name__)
PLATFORM = "twitter"


class TwitterCollector(BaseCollector):
    platform = PLATFORM

    def __init__(self, demo_mode: bool = False):
        super().__init__(demo_mode=demo_mode)
        self.bearer_token = os.getenv("TWITTER_BEARER_TOKEN", "")
        self.username = os.getenv("TWITTER_USERNAME", "demo_user")

    def _fetch_live_data(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        if not self.bearer_token:
            raise EnvironmentError("TWITTER_BEARER_TOKEN must be set")

        import tweepy  # type: ignore

        client = tweepy.Client(bearer_token=self.bearer_token)

        # ── User lookup ──────────────────────────────────────────────────
        user_resp = client.get_user(
            username=self.username,
            user_fields=["public_metrics", "profile_image_url"],
        )
        if not user_resp.data:
            raise ValueError(f"Twitter user '{self.username}' not found")

        user = user_resp.data
        metrics = user.public_metrics

        account = AccountSnapshot(
            platform=PLATFORM,
            username=self.username,
            followers=metrics["followers_count"],
            following=metrics["following_count"],
        )

        # ── Recent tweets (last 24 h) ─────────────────────────────────
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        tweets_resp = client.get_users_tweets(
            id=user.id,
            start_time=since,
            tweet_fields=["created_at", "public_metrics", "entities"],
            max_results=10,
        )

        posts: list[PostSnapshot] = []
        for tweet in tweets_resp.data or []:
            pm = tweet.public_metrics
            posts.append(PostSnapshot(
                platform=PLATFORM,
                post_id=str(tweet.id),
                title=tweet.text[:80],
                caption=tweet.text,
                post_url=f"https://twitter.com/{self.username}/status/{tweet.id}",
                published_at=tweet.created_at.isoformat() if tweet.created_at else "",
                views=pm.get("impression_count", 0),
                likes=pm.get("like_count", 0),
                comments=pm.get("reply_count", 0),
                shares=pm.get("retweet_count", 0),
                saves=pm.get("bookmark_count", 0),
            ))

        return account, posts

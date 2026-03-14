"""
Instagram Collector
-------------------
Live mode uses the Instagram Graph API (requires a Facebook Business account
and a long-lived access token).

Set in .env:
  INSTAGRAM_ACCESS_TOKEN=<long-lived-token>
  INSTAGRAM_USER_ID=<numeric-user-id>

Docs: https://developers.facebook.com/docs/instagram-api
"""

import logging
import os
from datetime import datetime, timedelta, timezone

import requests

from collector.base_collector import BaseCollector, AccountSnapshot, PostSnapshot

logger = logging.getLogger(__name__)
PLATFORM = "instagram"
GRAPH_BASE = "https://graph.facebook.com/v19.0"


class InstagramCollector(BaseCollector):
    platform = PLATFORM

    def __init__(self, demo_mode: bool = False):
        super().__init__(demo_mode=demo_mode)
        self.token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
        self.user_id = os.getenv("INSTAGRAM_USER_ID", "")

    def _get(self, path: str, **params) -> dict:
        params["access_token"] = self.token
        url = f"{GRAPH_BASE}/{path}"
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def _fetch_live_data(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        if not self.token or not self.user_id:
            raise EnvironmentError("INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_USER_ID must be set")

        # ── Account ─────────────────────────────────────────────────────
        profile = self._get(self.user_id,
                            fields="username,followers_count,follows_count,profile_views")
        account = AccountSnapshot(
            platform=PLATFORM,
            username=profile.get("username", ""),
            followers=profile.get("followers_count", 0),
            following=profile.get("follows_count", 0),
            profile_views=profile.get("profile_views", 0),
        )

        # ── Recent media ────────────────────────────────────────────────
        since_ts = int((datetime.now(timezone.utc) - timedelta(hours=24)).timestamp())
        media_resp = self._get(
            f"{self.user_id}/media",
            fields="id,caption,media_type,timestamp,permalink,"
                   "insights.metric(impressions,reach,likes,comments,shares,saved)",
            since=since_ts,
            limit=10,
        )

        posts: list[PostSnapshot] = []
        for item in media_resp.get("data", []):
            ins = {m["name"]: m["values"][0]["value"]
                   for m in item.get("insights", {}).get("data", [])}
            posts.append(PostSnapshot(
                platform=PLATFORM,
                post_id=item["id"],
                title=item.get("caption", "")[:80],
                caption=item.get("caption", ""),
                post_url=item.get("permalink", ""),
                published_at=item.get("timestamp", ""),
                views=ins.get("impressions", 0),
                likes=ins.get("likes", 0),
                comments=ins.get("comments", 0),
                shares=ins.get("shares", 0),
                saves=ins.get("saved", 0),
            ))

        return account, posts

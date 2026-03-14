"""
TikTok Collector
----------------
Live mode uses the TikTok Research API (requires approved access).

Set in .env:
  TIKTOK_CLIENT_KEY=<key>
  TIKTOK_CLIENT_SECRET=<secret>
  TIKTOK_USERNAME=<your-username>

Docs: https://developers.tiktok.com/doc/overview/

NOTE: TikTok's public API access is restricted. For production use,
consider a third-party analytics service (e.g., Sprout Social, Exolyt,
or unofficial scrapers). This collector falls back to demo mode gracefully.
"""

import logging
import os
from datetime import datetime, timedelta, timezone

import requests

from collector.base_collector import BaseCollector, AccountSnapshot, PostSnapshot

logger = logging.getLogger(__name__)
PLATFORM = "tiktok"
TIKTOK_BASE = "https://open.tiktokapis.com/v2"


class TikTokCollector(BaseCollector):
    platform = PLATFORM

    def __init__(self, demo_mode: bool = False):
        super().__init__(demo_mode=demo_mode)
        self.client_key = os.getenv("TIKTOK_CLIENT_KEY", "")
        self.client_secret = os.getenv("TIKTOK_CLIENT_SECRET", "")
        self.username = os.getenv("TIKTOK_USERNAME", "demo_user")
        self._token: str | None = None

    def _get_access_token(self) -> str:
        if self._token:
            return self._token
        resp = requests.post(
            f"{TIKTOK_BASE}/oauth/token/",
            data={
                "client_key": self.client_key,
                "client_secret": self.client_secret,
                "grant_type": "client_credentials",
            },
            timeout=15,
        )
        resp.raise_for_status()
        self._token = resp.json()["access_token"]
        return self._token

    def _fetch_live_data(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        if not self.client_key or not self.client_secret:
            raise EnvironmentError("TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET must be set")

        token = self._get_access_token()
        headers = {"Authorization": f"Bearer {token}"}

        # ── User info ────────────────────────────────────────────────────
        user_resp = requests.post(
            f"{TIKTOK_BASE}/research/user/info/",
            headers=headers,
            json={"username": self.username,
                  "fields": ["display_name", "follower_count", "following_count",
                             "profile_image"]},
            timeout=15,
        )
        user_resp.raise_for_status()
        u = user_resp.json().get("data", {}).get("user", {})

        account = AccountSnapshot(
            platform=PLATFORM,
            username=u.get("display_name", self.username),
            followers=u.get("follower_count", 0),
            following=u.get("following_count", 0),
        )

        # ── Recent videos ────────────────────────────────────────────────
        since = int((datetime.now(timezone.utc) - timedelta(hours=24)).timestamp())
        video_resp = requests.post(
            f"{TIKTOK_BASE}/research/video/query/",
            headers=headers,
            json={
                "query": {"and": [{"field": "username", "field_values": [self.username],
                                   "operation": "EQ"}]},
                "start_date": datetime.fromtimestamp(since).strftime("%Y%m%d"),
                "end_date": datetime.now().strftime("%Y%m%d"),
                "max_count": 10,
                "fields": ["id", "desc", "create_time", "share_url",
                           "view_count", "like_count", "comment_count",
                           "share_count", "collect_count"],
            },
            timeout=15,
        )
        video_resp.raise_for_status()

        posts: list[PostSnapshot] = []
        for v in video_resp.json().get("data", {}).get("videos", []):
            posts.append(PostSnapshot(
                platform=PLATFORM,
                post_id=str(v.get("id", "")),
                title=v.get("desc", "")[:80],
                caption=v.get("desc", ""),
                post_url=v.get("share_url", ""),
                published_at=datetime.fromtimestamp(v.get("create_time", 0)).isoformat(),
                views=v.get("view_count", 0),
                likes=v.get("like_count", 0),
                comments=v.get("comment_count", 0),
                shares=v.get("share_count", 0),
                saves=v.get("collect_count", 0),
            ))

        return account, posts

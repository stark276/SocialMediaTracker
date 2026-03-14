"""
YouTube Collector
-----------------
Live mode uses the YouTube Data API v3.
Set YOUTUBE_API_KEY in .env to enable live mode.

Required scopes (if using OAuth):
  https://www.googleapis.com/auth/youtube.readonly

Install extras:
  pip install google-api-python-client
"""

import logging
import os
from datetime import datetime, timedelta, timezone

from collector.base_collector import BaseCollector, AccountSnapshot, PostSnapshot

logger = logging.getLogger(__name__)
PLATFORM = "youtube"


class YouTubeCollector(BaseCollector):
    platform = PLATFORM

    def __init__(self, demo_mode: bool = False):
        super().__init__(demo_mode=demo_mode)
        self.api_key = os.getenv("YOUTUBE_API_KEY", "")
        self.channel_id = os.getenv("YOUTUBE_CHANNEL_ID", "")

    def _fetch_live_data(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        if not self.api_key or not self.channel_id:
            raise EnvironmentError("YOUTUBE_API_KEY and YOUTUBE_CHANNEL_ID must be set")

        # Lazy import — only needed in live mode
        from googleapiclient.discovery import build  # type: ignore

        youtube = build("youtube", "v3", developerKey=self.api_key)

        # ── Channel stats ───────────────────────────────────────────────
        ch_resp = youtube.channels().list(
            part="snippet,statistics",
            id=self.channel_id
        ).execute()

        ch = ch_resp["items"][0]
        stats = ch["statistics"]
        username = ch["snippet"]["title"]
        subscribers = int(stats.get("subscriberCount", 0))

        account = AccountSnapshot(
            platform=PLATFORM,
            username=username,
            followers=subscribers,
        )

        # ── Videos uploaded in the last 24 h ───────────────────────────
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()

        search_resp = youtube.search().list(
            part="id",
            channelId=self.channel_id,
            publishedAfter=since,
            type="video",
            maxResults=10,
        ).execute()

        video_ids = [item["id"]["videoId"] for item in search_resp.get("items", [])]
        posts: list[PostSnapshot] = []

        if video_ids:
            vid_resp = youtube.videos().list(
                part="snippet,statistics",
                id=",".join(video_ids),
            ).execute()

            for item in vid_resp.get("items", []):
                s = item["statistics"]
                sn = item["snippet"]
                posts.append(PostSnapshot(
                    platform=PLATFORM,
                    post_id=item["id"],
                    title=sn.get("title", ""),
                    caption=sn.get("description", "")[:300],
                    post_url=f"https://youtu.be/{item['id']}",
                    published_at=sn.get("publishedAt", ""),
                    views=int(s.get("viewCount", 0)),
                    likes=int(s.get("likeCount", 0)),
                    comments=int(s.get("commentCount", 0)),
                    shares=0,   # YouTube API does not expose share counts
                    saves=int(s.get("favoriteCount", 0)),
                ))

        return account, posts

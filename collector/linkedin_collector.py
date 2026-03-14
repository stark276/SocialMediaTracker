"""
LinkedIn Collector
------------------
Live mode uses the LinkedIn Marketing API.

Set in .env:
  LINKEDIN_ACCESS_TOKEN=<token>
  LINKEDIN_PERSON_URN=urn:li:person:<id>   # or urn:li:organization:<id>

Docs: https://learn.microsoft.com/en-us/linkedin/marketing/

NOTE: LinkedIn restricts analytics API access to certified Marketing Partners.
For personal profiles, consider exporting data manually from LinkedIn Analytics
and loading it via the manual_ingest() helper below. This collector falls back
to demo mode gracefully.
"""

import logging
import os
from datetime import datetime, timedelta, timezone

import requests

from collector.base_collector import BaseCollector, AccountSnapshot, PostSnapshot

logger = logging.getLogger(__name__)
PLATFORM = "linkedin"
LI_BASE = "https://api.linkedin.com/v2"


class LinkedInCollector(BaseCollector):
    platform = PLATFORM

    def __init__(self, demo_mode: bool = False):
        super().__init__(demo_mode=demo_mode)
        self.token = os.getenv("LINKEDIN_ACCESS_TOKEN", "")
        self.urn = os.getenv("LINKEDIN_PERSON_URN", "")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token}",
            "X-Restli-Protocol-Version": "2.0.0",
        }

    def _fetch_live_data(self) -> tuple[AccountSnapshot, list[PostSnapshot]]:
        if not self.token or not self.urn:
            raise EnvironmentError("LINKEDIN_ACCESS_TOKEN and LINKEDIN_PERSON_URN must be set")

        # ── Profile stats ────────────────────────────────────────────────
        profile_resp = requests.get(
            f"{LI_BASE}/networkSizes/{self.urn}",
            params={"edgeType": "CompanyFollowedByMember"},
            headers=self._headers(),
            timeout=15,
        )
        profile_resp.raise_for_status()
        followers = profile_resp.json().get("firstDegreeSize", 0)

        me_resp = requests.get(f"{LI_BASE}/me", headers=self._headers(), timeout=15)
        me_resp.raise_for_status()
        me = me_resp.json()
        username = f"{me.get('localizedFirstName', '')} {me.get('localizedLastName', '')}".strip()

        account = AccountSnapshot(
            platform=PLATFORM,
            username=username,
            followers=followers,
        )

        # ── Recent posts ─────────────────────────────────────────────────
        since_ms = int((datetime.now(timezone.utc) - timedelta(hours=24)).timestamp() * 1000)
        posts_resp = requests.get(
            f"{LI_BASE}/ugcPosts",
            params={"q": "authors", "authors": f"List({self.urn})", "count": 10},
            headers=self._headers(),
            timeout=15,
        )
        posts_resp.raise_for_status()

        posts: list[PostSnapshot] = []
        for item in posts_resp.json().get("elements", []):
            created = item.get("created", {}).get("time", 0)
            if created < since_ms:
                continue

            post_id = item.get("id", "")

            # Fetch post statistics
            stat_resp = requests.get(
                f"{LI_BASE}/organizationalEntityShareStatistics",
                params={"q": "organizationalEntity",
                        "organizationalEntity": self.urn,
                        "ugcPosts": f"List({post_id})"},
                headers=self._headers(),
                timeout=15,
            )
            stats: dict = {}
            if stat_resp.ok:
                elems = stat_resp.json().get("elements", [])
                if elems:
                    stats = elems[0].get("totalShareStatistics", {})

            text = (item.get("specificContent", {})
                    .get("com.linkedin.ugc.ShareContent", {})
                    .get("shareCommentary", {})
                    .get("text", ""))

            posts.append(PostSnapshot(
                platform=PLATFORM,
                post_id=post_id,
                title=text[:80],
                caption=text,
                post_url=f"https://www.linkedin.com/feed/update/{post_id}/",
                published_at=datetime.fromtimestamp(created / 1000).isoformat(),
                views=stats.get("impressionCount", 0),
                likes=stats.get("likeCount", 0),
                comments=stats.get("commentCount", 0),
                shares=stats.get("shareCount", 0),
                saves=stats.get("clickCount", 0),
            ))

        return account, posts

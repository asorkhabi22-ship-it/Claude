"""
Post Performance Tracker.

Fetches Instagram post insights via the Graph API and persists them locally
in analytics.json. This data feeds into the weekly performance report and
(over time) helps improve the content calendar by identifying what works.

Metrics tracked per post:
  - impressions  (total views including repeat)
  - reach        (unique accounts that saw the post)
  - saved        (number of saves — strong signal of value)
  - likes        (like count from insights, not public count)
  - comments     (comment count)
  - engagement_rate (= (likes + comments + saves) / reach * 100)

Usage:
    tracker = AnalyticsTracker(instagram_client)
    tracker.record_post(media_id, topic, content_type, post_format)
    # ... 24 hours later ...
    tracker.fetch_and_save(media_id)
    summary = tracker.get_content_type_summary()
"""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, date


ANALYTICS_FILE = "analytics.json"


@dataclass
class PostRecord:
    media_id: str
    posted_at: str          # ISO datetime
    topic: str
    content_type: str       # from CalendarEntry
    format: str             # single | carousel | reel
    impressions: int = 0
    reach: int = 0
    saved: int = 0
    likes: int = 0
    comments: int = 0
    engagement_rate: float = 0.0
    insights_fetched: bool = False


class AnalyticsTracker:
    """
    Persists post analytics to a local JSON file and provides summary helpers.
    """

    def __init__(self, instagram_client):
        """
        Args:
            instagram_client: An InstagramClient instance used to fetch insights
        """
        self.client = instagram_client

    # ------------------------------------------------------------------
    # Recording & fetching
    # ------------------------------------------------------------------

    def record_post(
        self,
        media_id: str,
        topic: str,
        content_type: str,
        post_format: str,
    ) -> None:
        """
        Create an initial record for a newly published post (no insights yet).
        Call this immediately after posting.
        """
        record = PostRecord(
            media_id=media_id,
            posted_at=datetime.now().isoformat(),
            topic=topic,
            content_type=content_type,
            format=post_format,
        )
        records = self._load()
        # Remove any existing record with the same media_id (avoid duplicates)
        records = [r for r in records if r.media_id != media_id]
        records.append(record)
        self._save(records)
        print(f"[Analytics] Recorded post {media_id} ({content_type} / {post_format})")

    def fetch_and_save(self, media_id: str) -> PostRecord | None:
        """
        Fetch insights for a post from the Graph API and update the local record.
        Best called 24 hours after posting (Instagram insights need time to populate).

        Returns the updated PostRecord, or None if media_id not found.
        """
        records = self._load()
        record = next((r for r in records if r.media_id == media_id), None)
        if record is None:
            print(f"[Analytics] No record found for media_id {media_id}")
            return None

        try:
            insights = self.client.get_post_insights(media_id)
            record.impressions = insights.get("impressions", 0)
            record.reach = insights.get("reach", 0)
            record.saved = insights.get("saved", 0)
            record.likes = insights.get("likes", 0)
            record.comments = insights.get("comments", 0)

            if record.reach > 0:
                record.engagement_rate = round(
                    (record.likes + record.comments + record.saved) / record.reach * 100, 2
                )
            record.insights_fetched = True

            updated = [r if r.media_id != media_id else record for r in records]
            self._save(updated)
            print(
                f"[Analytics] Updated insights for {media_id}: "
                f"reach={record.reach}, saves={record.saved}, ER={record.engagement_rate}%"
            )
        except Exception as e:
            print(f"[Analytics] Failed to fetch insights for {media_id}: {e}")

        return record

    # ------------------------------------------------------------------
    # Analysis helpers
    # ------------------------------------------------------------------

    def get_all_records(self) -> list[PostRecord]:
        """Return all tracked posts."""
        return self._load()

    def get_top_performers(self, n: int = 5, metric: str = "engagement_rate") -> list[PostRecord]:
        """Return the top N posts by a given metric."""
        records = [r for r in self._load() if r.insights_fetched]
        return sorted(records, key=lambda r: getattr(r, metric, 0), reverse=True)[:n]

    def get_content_type_summary(self) -> dict:
        """
        Return average performance per content_type.
        Example: {"educational": {"avg_reach": 1200, "avg_er": 4.5, "count": 8}, ...}
        """
        records = [r for r in self._load() if r.insights_fetched]
        summary: dict[str, dict] = {}

        for r in records:
            ct = r.content_type
            if ct not in summary:
                summary[ct] = {"reach": [], "engagement_rate": [], "saved": []}
            summary[ct]["reach"].append(r.reach)
            summary[ct]["engagement_rate"].append(r.engagement_rate)
            summary[ct]["saved"].append(r.saved)

        result = {}
        for ct, data in summary.items():
            count = len(data["reach"])
            result[ct] = {
                "count": count,
                "avg_reach": round(sum(data["reach"]) / count, 0) if count else 0,
                "avg_engagement_rate": round(sum(data["engagement_rate"]) / count, 2) if count else 0,
                "avg_saves": round(sum(data["saved"]) / count, 1) if count else 0,
            }
        return result

    def get_format_summary(self) -> dict:
        """Return average performance per post format (single / carousel / reel)."""
        records = [r for r in self._load() if r.insights_fetched]
        summary: dict[str, dict] = {}

        for r in records:
            fmt = r.format
            if fmt not in summary:
                summary[fmt] = {"reach": [], "engagement_rate": [], "saved": []}
            summary[fmt]["reach"].append(r.reach)
            summary[fmt]["engagement_rate"].append(r.engagement_rate)
            summary[fmt]["saved"].append(r.saved)

        result = {}
        for fmt, data in summary.items():
            count = len(data["reach"])
            result[fmt] = {
                "count": count,
                "avg_reach": round(sum(data["reach"]) / count, 0) if count else 0,
                "avg_engagement_rate": round(sum(data["engagement_rate"]) / count, 2) if count else 0,
                "avg_saves": round(sum(data["saved"]) / count, 1) if count else 0,
            }
        return result

    def get_pending_insight_fetches(self) -> list[PostRecord]:
        """Return posts that were published but whose insights haven't been fetched yet."""
        return [r for r in self._load() if not r.insights_fetched]

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------

    def _load(self) -> list[PostRecord]:
        if not os.path.exists(ANALYTICS_FILE):
            return []
        with open(ANALYTICS_FILE) as f:
            data = json.load(f)
        return [PostRecord(**item) for item in data]

    def _save(self, records: list[PostRecord]) -> None:
        with open(ANALYTICS_FILE, "w") as f:
            json.dump([asdict(r) for r in records], f, indent=2)

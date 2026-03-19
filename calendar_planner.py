"""
Content Calendar Planner — Claude Opus 4.6 agent.

Generates a structured weekly/monthly Instagram posting schedule with
varied content types, formats, and topics tailored to your brand.
The schedule is saved to content_calendar.json and consumed by the scheduler.
"""

import json
import os
from dataclasses import asdict, dataclass
from datetime import date, timedelta

import anthropic
from dotenv import load_dotenv

load_dotenv()


@dataclass
class CalendarEntry:
    date: str           # ISO format YYYY-MM-DD
    topic: str
    content_type: str   # motivational | educational | promotional | behind-the-scenes |
                        # product-spotlight | engagement-question | trend-reaction
    format: str         # single | carousel | reel
    context: str = ""   # optional extra guidance for the content agent


CALENDAR_FILE = "content_calendar.json"


class CalendarPlanner:
    """
    Uses Claude Opus 4.6 to generate a content calendar for a given number of days.
    Integrates trending topics from TrendingAgent when available.
    """

    SYSTEM_PROMPT = """You are a senior Instagram content strategist for a marketing business.
Create data-driven content calendars that balance content variety, consistent brand voice, and
maximum engagement. Follow the 80/20 rule: 80% value content, 20% promotional.

Always respond with valid JSON matching the exact schema requested."""

    def __init__(self, brand_name: str, brand_description: str, target_audience: str, tone: str):
        self.brand_name = brand_name
        self.brand_description = brand_description
        self.target_audience = target_audience
        self.tone = tone
        self.client = anthropic.Anthropic()

    def generate(self, days: int = 7, trending_topics: list[str] | None = None) -> list[CalendarEntry]:
        """
        Generate a content calendar for the next `days` days.

        Args:
            days: Number of days to plan (7 or 30 recommended)
            trending_topics: Optional list of trending topics from TrendingAgent

        Returns:
            List of CalendarEntry objects, one per day
        """
        start_date = date.today()
        date_list = [(start_date + timedelta(days=i)).isoformat() for i in range(days)]

        trending_section = ""
        if trending_topics:
            trending_section = f"\nCurrently trending topics to incorporate (use at least 2-3):\n" + "\n".join(
                f"- {t}" for t in trending_topics
            )

        prompt = f"""Create a {days}-day Instagram content calendar for:

Brand: {self.brand_name}
Description: {self.brand_description}
Target audience: {self.target_audience}
Tone: {self.tone}
{trending_section}

Dates to cover: {', '.join(date_list)}

Content type distribution (approximate):
- motivational: 15%
- educational: 25%
- promotional: 20%
- behind-the-scenes: 10%
- product-spotlight: 15%
- engagement-question: 10%
- trend-reaction: 5%

Format distribution (approximate):
- single: 60%
- carousel: 30%
- reel: 10%

Rules:
- No two consecutive posts with the same content_type
- Carousels for educational, product-spotlight, and behind-the-scenes content
- Reels for motivational, trend-reaction content
- Singles for engagement-question and promotional content
- Vary topics so no two posts in a week feel repetitive

Respond ONLY with a JSON array, one object per day:
[
  {{
    "date": "YYYY-MM-DD",
    "topic": "<specific post topic>",
    "content_type": "<one of the types above>",
    "format": "single|carousel|reel",
    "context": "<1-2 sentence guidance for the content writer>"
  }},
  ...
]"""

        response = self.client.messages.create(
            model="claude-opus-4-6",
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=self.SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        raw_text = next(b.text for b in response.content if b.type == "text").strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.split("```")[1]
            if raw_text.startswith("json"):
                raw_text = raw_text[4:]
        raw_text = raw_text.strip()

        data = json.loads(raw_text)
        entries = [CalendarEntry(**item) for item in data]
        print(f"[CalendarPlanner] Generated {len(entries)}-day calendar starting {date_list[0]}")
        return entries

    def save(self, entries: list[CalendarEntry], path: str = CALENDAR_FILE) -> None:
        """Persist the calendar to JSON."""
        with open(path, "w") as f:
            json.dump([asdict(e) for e in entries], f, indent=2)
        print(f"[CalendarPlanner] Saved calendar to {path}")

    def load(self, path: str = CALENDAR_FILE) -> list[CalendarEntry]:
        """Load a previously saved calendar from JSON."""
        with open(path) as f:
            data = json.load(f)
        return [CalendarEntry(**item) for item in data]

    def get_today(self, path: str = CALENDAR_FILE) -> CalendarEntry | None:
        """Return today's entry from the saved calendar, or None if not found."""
        today = date.today().isoformat()
        try:
            entries = self.load(path)
        except FileNotFoundError:
            return None
        for entry in entries:
            if entry.date == today:
                return entry
        return None

    def is_stale(self, path: str = CALENDAR_FILE) -> bool:
        """Return True if the calendar file is missing or doesn't cover today."""
        return self.get_today(path) is None

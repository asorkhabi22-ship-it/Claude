"""
Weekly AI Performance Report Generator — Claude Opus 4.6.

Runs every Monday morning. Reads analytics.json, analyzes performance
across the past week, and generates a Markdown report with:
  - What worked (top posts, best content types, best formats)
  - What didn't work
  - Actionable recommendations for next week's calendar
  - Suggested topics based on top performers

Reports are saved to reports/week_YYYY-WW.md
"""

import json
import os
from datetime import date, timedelta
from pathlib import Path

import anthropic

from analytics_tracker import AnalyticsTracker, PostRecord


REPORTS_DIR = "reports"


class PerformanceReporter:
    """
    Uses Claude Opus 4.6 to analyze post analytics and generate weekly reports.
    """

    SYSTEM_PROMPT = """You are a senior social media analytics consultant for a marketing business.
You analyze Instagram performance data and provide clear, actionable insights.
Your reports are direct and practical — no fluff, just what the data says and what to do about it.
Write in Markdown format suitable for a business report."""

    def __init__(self, brand_name: str, tracker: AnalyticsTracker):
        self.brand_name = brand_name
        self.tracker = tracker
        self.client = anthropic.Anthropic()

    def generate_report(self, weeks_back: int = 1) -> str:
        """
        Generate a performance report for the past N weeks.

        Args:
            weeks_back: How many weeks of data to analyze (default: 1)

        Returns:
            The report as a Markdown string. Also saves to reports/ directory.
        """
        cutoff = date.today() - timedelta(weeks=weeks_back)
        all_records = self.tracker.get_all_records()
        recent = [
            r for r in all_records
            if r.insights_fetched and r.posted_at[:10] >= cutoff.isoformat()
        ]

        if not recent:
            msg = f"No analytics data available for the past {weeks_back} week(s)."
            print(f"[Reporter] {msg}")
            return msg

        content_summary = self.tracker.get_content_type_summary()
        format_summary = self.tracker.get_format_summary()
        top_posts = self.tracker.get_top_performers(n=3)

        data_payload = {
            "period": f"{cutoff.isoformat()} to {date.today().isoformat()}",
            "total_posts": len(recent),
            "posts": [
                {
                    "topic": r.topic,
                    "content_type": r.content_type,
                    "format": r.format,
                    "reach": r.reach,
                    "impressions": r.impressions,
                    "likes": r.likes,
                    "comments": r.comments,
                    "saves": r.saved,
                    "engagement_rate": r.engagement_rate,
                }
                for r in recent
            ],
            "content_type_averages": content_summary,
            "format_averages": format_summary,
            "top_3_posts": [
                {"topic": r.topic, "content_type": r.content_type, "engagement_rate": r.engagement_rate}
                for r in top_posts
            ],
        }

        prompt = f"""Analyze this Instagram performance data for {self.brand_name} and write a weekly report.

Data:
{json.dumps(data_payload, indent=2)}

Write a Markdown report with these sections:

# Weekly Instagram Performance Report — {data_payload['period']}

## At a Glance
Brief 2-3 sentence summary of overall performance.

## Top Performers
What posts drove the most engagement and why.

## Content Type Analysis
Which content types (educational, promotional, etc.) performed best vs. worst.
Include specific numbers from the data.

## Format Analysis
How single posts, carousels, and reels compared.
Recommend format mix adjustments if needed.

## What to Do Differently
2-3 specific, actionable changes for next week based on the data.

## Recommended Topics for Next Week
5 specific post topic suggestions based on what's working.
Format as a bulleted list with the recommended format (single/carousel/reel) for each.

Keep the report concise and actionable. Use tables where helpful."""

        response = self.client.messages.create(
            model="claude-opus-4-6",
            max_tokens=2048,
            thinking={"type": "adaptive"},
            system=self.SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        report_text = next(b.text for b in response.content if b.type == "text")

        # Save to file
        week_label = date.today().strftime("%Y-W%W")
        Path(REPORTS_DIR).mkdir(exist_ok=True)
        report_path = os.path.join(REPORTS_DIR, f"week_{week_label}.md")
        with open(report_path, "w") as f:
            f.write(report_text)

        print(f"[Reporter] Report saved to {report_path}")
        print(report_text)
        return report_text

    def get_topic_recommendations(self) -> list[str]:
        """
        Return a list of recommended topics for next week based on top performers.
        Useful for seeding the CalendarPlanner.
        """
        top = self.tracker.get_top_performers(n=5)
        return [r.topic for r in top]

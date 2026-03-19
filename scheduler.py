"""
Daily Instagram posting scheduler — full automation suite.

Job schedule:
  Daily   09:00  run_daily_post()          — generate + publish today's post
  Daily   09:30  fetch_yesterday_insights() — pull analytics for yesterday's post
  Monday  08:00  weekly_tasks()             — trends → calendar → performance report

Usage:
    python scheduler.py             # start the scheduler (runs indefinitely)
    python scheduler.py --now       # trigger one post immediately and exit
    python scheduler.py --preview   # generate content but don't post (dry run)
    python scheduler.py --report    # generate this week's performance report and exit
    python scheduler.py --calendar  # regenerate next 7-day calendar and exit
"""

import argparse
import json
import logging
import os
import sys
from datetime import date, datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv

from analytics_tracker import AnalyticsTracker
from calendar_planner import CalendarPlanner, CalendarEntry
from carousel_generator import CarouselGenerator
from content_agent import ContentGenerationAgent
from image_service import generate_image_url
from instagram_client import InstagramClient
from performance_reporter import PerformanceReporter
from reels_generator import ReelsGenerator
from trending_agent import TrendingAgent

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("scheduler")

# ---------------------------------------------------------------------------
# Brand configuration — edit these or set via .env
# ---------------------------------------------------------------------------

BRAND_CONFIG = {
    "brand_name": os.getenv("BRAND_NAME", "My Marketing Business"),
    "brand_description": os.getenv(
        "BRAND_DESCRIPTION",
        "A digital marketing agency helping businesses grow their online presence",
    ),
    "target_audience": os.getenv(
        "TARGET_AUDIENCE",
        "Small business owners and entrepreneurs aged 25-45",
    ),
    "tone": os.getenv("BRAND_TONE", "professional yet approachable"),
}

NICHE_KEYWORDS = [
    kw.strip()
    for kw in os.getenv("NICHE_KEYWORDS", "social media marketing,small business,Instagram growth").split(",")
    if kw.strip()
]

# Schedule config
POST_TIME_HOUR = int(os.getenv("POST_TIME_HOUR", "9"))
POST_TIME_MINUTE = int(os.getenv("POST_TIME_MINUTE", "0"))
POST_TIMEZONE = os.getenv("POST_TIMEZONE", "America/New_York")

# Persistent store for the last posted media_id (for 24h insight fetch)
LAST_POST_FILE = ".last_post.json"


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _instagram_client() -> InstagramClient:
    return InstagramClient(
        access_token=os.environ["INSTAGRAM_ACCESS_TOKEN"],
        instagram_account_id=os.environ["INSTAGRAM_ACCOUNT_ID"],
    )


def _analytics_tracker() -> AnalyticsTracker:
    return AnalyticsTracker(_instagram_client())


def _calendar_planner() -> CalendarPlanner:
    return CalendarPlanner(**BRAND_CONFIG)


def _save_last_post(media_id: str, entry: CalendarEntry) -> None:
    with open(LAST_POST_FILE, "w") as f:
        json.dump({
            "media_id": media_id,
            "date": entry.date,
            "topic": entry.topic,
            "content_type": entry.content_type,
            "format": entry.format,
        }, f)


def _load_last_post() -> dict | None:
    if not os.path.exists(LAST_POST_FILE):
        return None
    with open(LAST_POST_FILE) as f:
        return json.load(f)


def _load_or_regenerate_calendar(trending_topics: list[str] | None = None) -> CalendarEntry | None:
    """Return today's CalendarEntry, regenerating the calendar if it's stale."""
    planner = _calendar_planner()
    if planner.is_stale():
        log.info("Calendar is stale or missing — regenerating for the next 7 days...")
        entries = planner.generate(days=7, trending_topics=trending_topics)
        planner.save(entries)
    return planner.get_today()


# ---------------------------------------------------------------------------
# Daily 09:00 — generate and publish today's post
# ---------------------------------------------------------------------------

def run_daily_post(dry_run: bool = False) -> None:
    log.info("=== Daily post job starting ===")

    entry = _load_or_regenerate_calendar()
    if entry is None:
        log.error("No calendar entry found for today (%s). Skipping.", date.today().isoformat())
        return

    log.info("Today's entry: [%s / %s] %s", entry.content_type, entry.format, entry.topic)

    # Route to the correct generator
    if entry.format == "carousel":
        _run_carousel_post(entry, dry_run)
    elif entry.format == "reel":
        _run_reel_post(entry, dry_run)
    else:
        _run_single_post(entry, dry_run)


def _run_single_post(entry: CalendarEntry, dry_run: bool) -> None:
    agent = ContentGenerationAgent(**BRAND_CONFIG)
    post = agent.generate_post(entry.topic, context=entry.context)
    caption = agent.build_full_caption(post)

    log.info("--- Caption ---\n%s", caption)
    log.info("--- Image Prompt ---\n%s", post.image_prompt)

    if dry_run:
        log.info("[DRY RUN] Skipping image generation and posting.")
        return

    image_url = generate_image_url(post.image_prompt)
    media_id = _instagram_client().post_image(image_url, caption)
    _save_last_post(media_id, entry)
    _analytics_tracker().record_post(media_id, entry.topic, entry.content_type, entry.format)
    log.info("=== Single post published: %s ===", media_id)


def _run_carousel_post(entry: CalendarEntry, dry_run: bool) -> None:
    generator = CarouselGenerator(**BRAND_CONFIG)
    content = generator.generate(entry.topic, context=entry.context)
    caption = generator.build_full_caption(content)

    log.info("--- Carousel Caption ---\n%s", caption)
    log.info("--- %d Slides ---", len(content.slides))
    for slide in content.slides:
        log.info("  Slide %d: %s", slide.slide_number, slide.headline)

    if dry_run:
        log.info("[DRY RUN] Skipping image generation and posting.")
        return

    image_urls = [generate_image_url(prompt) for prompt in generator.get_image_prompts(content)]
    media_id = _instagram_client().post_carousel(image_urls, caption)
    _save_last_post(media_id, entry)
    _analytics_tracker().record_post(media_id, entry.topic, entry.content_type, entry.format)
    log.info("=== Carousel published: %s (%d slides) ===", media_id, len(image_urls))


def _run_reel_post(entry: CalendarEntry, dry_run: bool) -> None:
    generator = ReelsGenerator(**BRAND_CONFIG)
    script = generator.generate(entry.topic, context=entry.context)
    caption = generator.build_full_caption(script)

    generator.print_script(script)

    if dry_run:
        log.info("[DRY RUN] Reel script generated. Supply a video URL to publish.")
        return

    video_url = os.getenv("REEL_VIDEO_URL")
    if not video_url:
        log.warning(
            "REEL_VIDEO_URL not set — skipping Reel publish. "
            "Record the video using the script above and set REEL_VIDEO_URL in .env."
        )
        return

    thumbnail_url = generate_image_url(script.thumbnail_prompt) if os.getenv("IMAGE_PROVIDER", "mock") != "mock" else None
    media_id = _instagram_client().post_reel(video_url, caption, cover_url=thumbnail_url)
    _save_last_post(media_id, entry)
    _analytics_tracker().record_post(media_id, entry.topic, entry.content_type, entry.format)
    log.info("=== Reel published: %s ===", media_id)


# ---------------------------------------------------------------------------
# Daily 09:30 — fetch insights for yesterday's post
# ---------------------------------------------------------------------------

def fetch_yesterday_insights() -> None:
    log.info("=== Fetching insights for yesterday's post ===")
    last = _load_last_post()
    if not last:
        log.info("No last post record found. Skipping.")
        return

    tracker = _analytics_tracker()
    record = tracker.fetch_and_save(last["media_id"])
    if record:
        log.info(
            "Insights: reach=%d, saves=%d, likes=%d, ER=%.2f%%",
            record.reach, record.saved, record.likes, record.engagement_rate,
        )

    # Also catch up any other pending posts
    pending = [r for r in tracker.get_pending_insight_fetches() if r.media_id != last["media_id"]]
    for p in pending:
        log.info("Catching up insights for older post: %s (%s)", p.media_id, p.posted_at[:10])
        tracker.fetch_and_save(p.media_id)


# ---------------------------------------------------------------------------
# Monday 08:00 — weekly tasks
# ---------------------------------------------------------------------------

def weekly_tasks() -> None:
    log.info("=== Weekly tasks starting ===")

    # 1. Fetch trending topics
    log.info("Fetching trending topics...")
    try:
        trend_agent = TrendingAgent(
            brand_name=BRAND_CONFIG["brand_name"],
            brand_description=BRAND_CONFIG["brand_description"],
            target_audience=BRAND_CONFIG["target_audience"],
            niche_keywords=NICHE_KEYWORDS,
        )
        trending = trend_agent.fetch_trends(count=8)
    except Exception as e:
        log.warning("Trend fetch failed (%s) — generating calendar without trends.", e)
        trending = None

    # 2. Regenerate the 7-day calendar with fresh trending topics
    log.info("Regenerating content calendar...")
    planner = _calendar_planner()
    entries = planner.generate(days=7, trending_topics=trending)
    planner.save(entries)
    log.info("New calendar saved for %s → %s", entries[0].date, entries[-1].date)

    # 3. Generate the weekly performance report
    log.info("Generating performance report...")
    try:
        tracker = _analytics_tracker()
        reporter = PerformanceReporter(BRAND_CONFIG["brand_name"], tracker)
        reporter.generate_report(weeks_back=1)
    except Exception as e:
        log.warning("Performance report failed: %s", e)

    log.info("=== Weekly tasks complete ===")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Instagram automation scheduler")
    parser.add_argument("--now", action="store_true", help="Post immediately and exit")
    parser.add_argument("--preview", action="store_true", help="Generate content but don't post")
    parser.add_argument("--report", action="store_true", help="Generate performance report and exit")
    parser.add_argument("--calendar", action="store_true", help="Regenerate 7-day calendar and exit")
    args = parser.parse_args()

    if args.now:
        run_daily_post(dry_run=False)
        return

    if args.preview:
        run_daily_post(dry_run=True)
        return

    if args.report:
        tracker = _analytics_tracker()
        reporter = PerformanceReporter(BRAND_CONFIG["brand_name"], tracker)
        reporter.generate_report()
        return

    if args.calendar:
        planner = _calendar_planner()
        entries = planner.generate(days=7)
        planner.save(entries)
        for e in entries:
            print(f"  {e.date}  [{e.format:8s}] [{e.content_type:20s}] {e.topic}")
        return

    # Start the full scheduler
    scheduler = BlockingScheduler(timezone=POST_TIMEZONE)

    # Daily post at configured time
    scheduler.add_job(
        run_daily_post,
        trigger=CronTrigger(hour=POST_TIME_HOUR, minute=POST_TIME_MINUTE, timezone=POST_TIMEZONE),
        id="daily_post",
        name="Daily Instagram Post",
        misfire_grace_time=3600,
    )

    # Fetch insights 30 minutes after posting
    scheduler.add_job(
        fetch_yesterday_insights,
        trigger=CronTrigger(hour=POST_TIME_HOUR, minute=POST_TIME_MINUTE + 30, timezone=POST_TIMEZONE),
        id="daily_insights",
        name="Fetch Post Insights",
        misfire_grace_time=3600,
    )

    # Weekly tasks every Monday at 8 AM
    scheduler.add_job(
        weekly_tasks,
        trigger=CronTrigger(day_of_week="mon", hour=8, minute=0, timezone=POST_TIMEZONE),
        id="weekly_tasks",
        name="Weekly Trends + Calendar + Report",
        misfire_grace_time=7200,
    )

    log.info(
        "Scheduler started. Daily post at %02d:%02d %s | Weekly tasks every Monday 08:00.",
        POST_TIME_HOUR, POST_TIME_MINUTE, POST_TIMEZONE,
    )
    log.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped.")


if __name__ == "__main__":
    main()

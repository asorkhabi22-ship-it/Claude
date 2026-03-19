"""
Daily Instagram posting scheduler.

Runs a background APScheduler job that:
  1. Picks today's topic from a rotating list (or uses AI to pick one)
  2. Generates caption + image prompt via Claude
  3. Generates an image (via a configurable image service)
  4. Posts to Instagram via the Graph API

Usage:
    python scheduler.py            # start the scheduler (runs indefinitely)
    python scheduler.py --now      # trigger one post immediately and exit
    python scheduler.py --preview  # generate content but don't post (dry run)
"""

import argparse
import logging
import os
import sys
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv

from content_agent import ContentGenerationAgent
from instagram_client import InstagramClient
from image_service import generate_image_url

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("scheduler")


# ---------------------------------------------------------------------------
# Configuration — edit these for your brand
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

# Rotating list of post topics — the scheduler cycles through these day by day.
# You can also set DAILY_TOPICS as a comma-separated env var.
DEFAULT_TOPICS = [
    "Monday motivation for business owners",
    "Marketing tip of the week",
    "Behind-the-scenes look at our work",
    "Client success story spotlight",
    "Industry trend insight",
    "Quick social media tip",
    "Weekend inspiration",
]

DAILY_TOPICS: list[str] = (
    [t.strip() for t in os.getenv("DAILY_TOPICS", "").split(",") if t.strip()]
    or DEFAULT_TOPICS
)

# Cron expression for when to post each day (default: 9:00 AM)
POST_TIME_HOUR = int(os.getenv("POST_TIME_HOUR", "9"))
POST_TIME_MINUTE = int(os.getenv("POST_TIME_MINUTE", "0"))
POST_TIMEZONE = os.getenv("POST_TIMEZONE", "America/New_York")


# ---------------------------------------------------------------------------
# Core posting logic
# ---------------------------------------------------------------------------

def get_todays_topic() -> str:
    """Pick a topic based on the current day of the year (rotates through the list)."""
    day_of_year = datetime.now().timetuple().tm_yday
    index = day_of_year % len(DAILY_TOPICS)
    topic = DAILY_TOPICS[index]
    log.info("Today's topic (day %d, index %d): %s", day_of_year, index, topic)
    return topic


def run_daily_post(dry_run: bool = False) -> None:
    """
    Main job: generate content and post to Instagram.
    Set dry_run=True to generate and log content without actually posting.
    """
    log.info("=== Starting daily Instagram post job ===")

    # 1. Build the content agent
    agent = ContentGenerationAgent(**BRAND_CONFIG)

    # 2. Pick today's topic
    topic = get_todays_topic()

    # 3. Generate content
    log.info("Generating content for topic: %s", topic)
    post = agent.generate_post(topic)
    full_caption = agent.build_full_caption(post)

    log.info("--- Generated Caption ---\n%s", full_caption)
    log.info("--- Image Prompt ---\n%s", post.image_prompt)

    if dry_run:
        log.info("[DRY RUN] Skipping image generation and Instagram posting.")
        return

    # 4. Generate the image (configure your preferred service in image_service.py)
    log.info("Generating image...")
    image_url = generate_image_url(post.image_prompt)
    log.info("Image URL: %s", image_url)

    # 5. Post to Instagram
    instagram = InstagramClient(
        access_token=os.environ["INSTAGRAM_ACCESS_TOKEN"],
        instagram_account_id=os.environ["INSTAGRAM_ACCOUNT_ID"],
    )
    media_id = instagram.post_image(image_url, full_caption)
    log.info("=== Post published! Media ID: %s ===", media_id)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Instagram daily posting scheduler")
    parser.add_argument("--now", action="store_true", help="Post immediately and exit")
    parser.add_argument("--preview", action="store_true", help="Generate content but don't post (dry run)")
    args = parser.parse_args()

    if args.now:
        run_daily_post(dry_run=False)
        return

    if args.preview:
        run_daily_post(dry_run=True)
        return

    # Start the scheduler
    scheduler = BlockingScheduler(timezone=POST_TIMEZONE)
    scheduler.add_job(
        run_daily_post,
        trigger=CronTrigger(
            hour=POST_TIME_HOUR,
            minute=POST_TIME_MINUTE,
            timezone=POST_TIMEZONE,
        ),
        id="daily_instagram_post",
        name="Daily Instagram Post",
        misfire_grace_time=3600,  # allow up to 1 hour late if process was down
    )

    log.info(
        "Scheduler started. Will post daily at %02d:%02d %s.",
        POST_TIME_HOUR,
        POST_TIME_MINUTE,
        POST_TIMEZONE,
    )
    log.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped.")


if __name__ == "__main__":
    main()

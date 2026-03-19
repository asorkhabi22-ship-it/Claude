"""
Instagram Graph API client for posting images, carousels, reels, and reading insights.

Requires:
  - A Facebook Developer App
  - An Instagram Business or Creator account linked to a Facebook Page
  - A long-lived Page Access Token with these permissions:
      instagram_basic, instagram_content_publish, instagram_insights
  - The Instagram Business Account ID (not the username)

Graph API docs: https://developers.facebook.com/docs/instagram-api/
"""

import time
import requests


GRAPH_API_VERSION = "v22.0"
GRAPH_BASE_URL = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


class InstagramClient:
    def __init__(self, access_token: str, instagram_account_id: str):
        self.access_token = access_token
        self.account_id = instagram_account_id

    def _get(self, endpoint: str, params: dict = None) -> dict:
        url = f"{GRAPH_BASE_URL}/{endpoint}"
        params = {**(params or {}), "access_token": self.access_token}
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    def _post(self, endpoint: str, data: dict = None) -> dict:
        url = f"{GRAPH_BASE_URL}/{endpoint}"
        data = {**(data or {}), "access_token": self.access_token}
        response = requests.post(url, data=data, timeout=60)
        response.raise_for_status()
        return response.json()

    def create_image_container(self, image_url: str, caption: str) -> str:
        """
        Step 1: Upload image metadata to Instagram. Returns a container ID.
        The image must be publicly accessible via HTTPS.
        """
        result = self._post(
            f"{self.account_id}/media",
            {
                "image_url": image_url,
                "caption": caption,
            },
        )
        container_id = result.get("id")
        if not container_id:
            raise RuntimeError(f"Failed to create media container: {result}")
        return container_id

    def get_container_status(self, container_id: str) -> str:
        """Check if the container is ready to publish (status_code == FINISHED)."""
        result = self._get(container_id, {"fields": "status_code,status"})
        return result.get("status_code", "UNKNOWN")

    def publish_container(self, container_id: str) -> str:
        """
        Step 2: Publish the container. Returns the published media ID.
        Only call this once status_code == FINISHED.
        """
        result = self._post(
            f"{self.account_id}/media_publish",
            {"creation_id": container_id},
        )
        media_id = result.get("id")
        if not media_id:
            raise RuntimeError(f"Failed to publish media: {result}")
        return media_id

    def _wait_for_container(self, container_id: str, max_attempts: int = 10, label: str = "") -> None:
        """Poll a media container until it reaches FINISHED status."""
        prefix = f"[{label}] " if label else ""
        for attempt in range(1, max_attempts + 1):
            status = self.get_container_status(container_id)
            print(f"[Instagram] {prefix}Container status ({attempt}/{max_attempts}): {status}")
            if status == "FINISHED":
                return
            if status == "ERROR":
                raise RuntimeError(f"Container processing failed for {container_id}")
            time.sleep(5)
        raise TimeoutError(f"Container {container_id} did not finish processing in time")

    def post_image(self, image_url: str, caption: str, max_poll_attempts: int = 10) -> str:
        """
        Full two-step publish flow: create container → wait for processing → publish.
        Returns the published media ID.

        Args:
            image_url: Publicly accessible HTTPS URL of the image to post.
            caption: Post caption (hashtags and emojis are supported).
            max_poll_attempts: How many times to check container status before giving up.
        """
        print(f"[Instagram] Creating media container for image: {image_url[:60]}...")
        container_id = self.create_image_container(image_url, caption)
        print(f"[Instagram] Container created: {container_id}")
        self._wait_for_container(container_id, max_attempts=max_poll_attempts)
        media_id = self.publish_container(container_id)
        print(f"[Instagram] Published successfully! Media ID: {media_id}")
        return media_id

    def post_carousel(self, image_urls: list, caption: str, max_poll_attempts: int = 10) -> str:
        """
        Publish a multi-image carousel post.

        Args:
            image_urls: List of 2–10 publicly accessible HTTPS image URLs.
            caption: Caption for the carousel (applied to the album, not individual slides).
            max_poll_attempts: Times to poll each container before giving up.

        Returns:
            Published media ID of the carousel album.
        """
        if not 2 <= len(image_urls) <= 10:
            raise ValueError(f"Carousels require 2–10 images, got {len(image_urls)}")

        # Step 1: Create a child container for each image
        child_ids = []
        for i, url in enumerate(image_urls, 1):
            print(f"[Instagram] Creating child container {i}/{len(image_urls)}: {url[:60]}...")
            result = self._post(
                f"{self.account_id}/media",
                {"image_url": url, "is_carousel_item": "true"},
            )
            child_id = result.get("id")
            if not child_id:
                raise RuntimeError(f"Failed to create child container for image {i}: {result}")
            child_ids.append(child_id)

        # Step 2: Wait for all child containers to finish processing
        for i, child_id in enumerate(child_ids, 1):
            self._wait_for_container(child_id, max_attempts=max_poll_attempts, label=f"child {i}/{len(child_ids)}")

        # Step 3: Create the carousel container
        print(f"[Instagram] Creating carousel container with {len(child_ids)} images...")
        result = self._post(
            f"{self.account_id}/media",
            {
                "media_type": "CAROUSEL_ALBUM",
                "children": ",".join(child_ids),
                "caption": caption,
            },
        )
        carousel_id = result.get("id")
        if not carousel_id:
            raise RuntimeError(f"Failed to create carousel container: {result}")

        # Step 4: Wait for the carousel container
        self._wait_for_container(carousel_id, max_attempts=max_poll_attempts, label="carousel")

        # Step 5: Publish
        media_id = self.publish_container(carousel_id)
        print(f"[Instagram] Carousel published! Media ID: {media_id} ({len(image_urls)} slides)")
        return media_id

    def post_reel(
        self,
        video_url: str,
        caption: str,
        cover_url: str | None = None,
        max_poll_attempts: int = 20,
    ) -> str:
        """
        Publish a Reel (short-form video).

        Args:
            video_url: Publicly accessible HTTPS URL of the video file (MP4 or MOV, 3–90s).
            caption: Caption for the Reel.
            cover_url: Optional HTTPS URL of the thumbnail/cover image.
            max_poll_attempts: Times to poll the container (videos take longer than images).

        Returns:
            Published media ID.
        """
        data: dict = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
        }
        if cover_url:
            data["cover_url"] = cover_url

        print(f"[Instagram] Creating Reel container: {video_url[:60]}...")
        result = self._post(f"{self.account_id}/media", data)
        container_id = result.get("id")
        if not container_id:
            raise RuntimeError(f"Failed to create Reel container: {result}")

        # Videos take longer to process — poll with longer sleep
        print(f"[Instagram] Waiting for Reel to process (this can take 1–2 minutes)...")
        for attempt in range(1, max_poll_attempts + 1):
            status = self.get_container_status(container_id)
            print(f"[Instagram] Reel status ({attempt}/{max_poll_attempts}): {status}")
            if status == "FINISHED":
                break
            if status == "ERROR":
                raise RuntimeError(f"Reel processing failed for {container_id}")
            time.sleep(10)  # longer sleep for video processing
        else:
            raise TimeoutError(f"Reel container {container_id} did not finish processing in time")

        media_id = self.publish_container(container_id)
        print(f"[Instagram] Reel published! Media ID: {media_id}")
        return media_id

    def get_post_insights(self, media_id: str) -> dict:
        """
        Fetch engagement insights for a published post.
        Requires instagram_insights permission.

        Args:
            media_id: The published media ID returned by post_image/post_carousel/post_reel.

        Returns:
            Dict with keys: impressions, reach, saved, likes, comments
            (some metrics may be 0 if not available for the post type)
        """
        metrics = "impressions,reach,saved"
        result = self._get(f"{media_id}/insights", {"metric": metrics})

        insights: dict = {}
        for item in result.get("data", []):
            insights[item["name"]] = item.get("value", 0)

        # likes and comments come from the media object, not insights
        media = self._get(media_id, {"fields": "like_count,comments_count"})
        insights["likes"] = media.get("like_count", 0)
        insights["comments"] = media.get("comments_count", 0)

        return insights

    def get_account_info(self) -> dict:
        """Verify credentials and return basic account info."""
        return self._get(
            self.account_id,
            {"fields": "id,name,biography,followers_count,media_count"},
        )

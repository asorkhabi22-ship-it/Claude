"""
Instagram Graph API client for posting images and captions.

Requires:
  - A Facebook Developer App
  - An Instagram Business or Creator account linked to a Facebook Page
  - A long-lived Page Access Token with instagram_basic, instagram_content_publish permissions
  - The Instagram Business Account ID (not the username)

Graph API docs: https://developers.facebook.com/docs/instagram-api/
"""

import os
import requests
from pathlib import Path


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

    def post_image(self, image_url: str, caption: str, max_poll_attempts: int = 10) -> str:
        """
        Full two-step publish flow: create container → wait for processing → publish.
        Returns the published media ID.

        Args:
            image_url: Publicly accessible HTTPS URL of the image to post.
            caption: Post caption (hashtags and emojis are supported).
            max_poll_attempts: How many times to check container status before giving up.
        """
        import time

        print(f"[Instagram] Creating media container for image: {image_url[:60]}...")
        container_id = self.create_image_container(image_url, caption)
        print(f"[Instagram] Container created: {container_id}")

        for attempt in range(1, max_poll_attempts + 1):
            status = self.get_container_status(container_id)
            print(f"[Instagram] Container status ({attempt}/{max_poll_attempts}): {status}")
            if status == "FINISHED":
                break
            if status == "ERROR":
                raise RuntimeError(f"Container processing failed for {container_id}")
            time.sleep(5)
        else:
            raise TimeoutError(f"Container {container_id} did not finish processing in time")

        media_id = self.publish_container(container_id)
        print(f"[Instagram] Published successfully! Media ID: {media_id}")
        return media_id

    def get_account_info(self) -> dict:
        """Verify credentials and return basic account info."""
        return self._get(
            self.account_id,
            {"fields": "id,name,biography,followers_count,media_count"},
        )

"""
Image generation service — pluggable adapter layer.

By default this module calls the Stability AI REST API (stable-diffusion-xl).
You can swap in any other service (DALL-E 3, Midjourney, Replicate, etc.)
by replacing the implementation of `generate_image_url`.

The function must return a **publicly accessible HTTPS URL** that Instagram's
servers can download. Temporary signed URLs from S3/GCS work fine as long as
they remain valid long enough for Instagram to download them (~5 min).

Environment variables:
  STABILITY_API_KEY  — Stability AI API key (required for default implementation)
  IMAGE_UPLOAD_URL   — Optional: a pre-signed S3/GCS URL to upload the image to
                       before passing to Instagram. Required if your generator
                       returns raw bytes instead of a public URL.
"""

import base64
import os
import tempfile

import requests


def generate_image_url(prompt: str) -> str:
    """
    Generate an image from a text prompt and return a public HTTPS URL.

    Swap out this implementation to use a different image service.
    """
    provider = os.getenv("IMAGE_PROVIDER", "stability").lower()

    if provider == "stability":
        return _stability_generate(prompt)
    elif provider == "dalle":
        return _dalle_generate(prompt)
    elif provider == "mock":
        # For testing: returns a royalty-free placeholder
        print("[image_service] MOCK mode — returning placeholder image URL")
        return "https://picsum.photos/1080/1080"
    else:
        raise ValueError(f"Unknown IMAGE_PROVIDER: {provider!r}. Set to 'stability', 'dalle', or 'mock'.")


# ---------------------------------------------------------------------------
# Stability AI (Stable Diffusion XL)
# ---------------------------------------------------------------------------

def _stability_generate(prompt: str) -> str:
    """
    Generate an image with Stability AI and upload it so Instagram can access it.

    Returns a public URL. By default, uploads to a configurable S3/GCS endpoint.
    For quick testing set IMAGE_PROVIDER=mock instead.
    """
    api_key = os.environ["STABILITY_API_KEY"]

    response = requests.post(
        "https://api.stability.ai/v1/generation/stable-diffusion-xl-1024-v1-0/text-to-image",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        json={
            "text_prompts": [
                {"text": prompt, "weight": 1.0},
                {"text": "blurry, low quality, text, watermark", "weight": -1.0},
            ],
            "cfg_scale": 7,
            "height": 1024,
            "width": 1024,
            "samples": 1,
            "steps": 30,
        },
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()

    image_bytes = base64.b64decode(data["artifacts"][0]["base64"])
    return _upload_image_bytes(image_bytes, filename="post.png")


# ---------------------------------------------------------------------------
# OpenAI DALL-E 3
# ---------------------------------------------------------------------------

def _dalle_generate(prompt: str) -> str:
    """Generate an image with DALL-E 3. Returns the temporary OpenAI URL."""
    import openai  # pip install openai

    client = openai.OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    result = client.images.generate(
        model="dall-e-3",
        prompt=prompt,
        size="1024x1024",
        quality="standard",
        n=1,
    )
    # DALL-E URLs expire after ~1 hour — enough time for Instagram to download
    return result.data[0].url


# ---------------------------------------------------------------------------
# Upload helper — post raw bytes to a pre-signed URL or a simple HTTP endpoint
# ---------------------------------------------------------------------------

def _upload_image_bytes(image_bytes: bytes, filename: str = "image.png") -> str:
    """
    Upload raw image bytes to a public URL.

    Configure one of:
      IMAGE_UPLOAD_URL  — A pre-signed PUT URL (S3, GCS, Azure Blob)
      IMAGE_UPLOAD_POST_URL — A simple HTTP POST endpoint that returns {"url": "..."}

    If neither is set and the bytes come from a service that gives a URL directly,
    skip this step entirely and return the URL from the service.
    """
    upload_put_url = os.getenv("IMAGE_UPLOAD_URL")
    upload_post_url = os.getenv("IMAGE_UPLOAD_POST_URL")

    if upload_put_url:
        # e.g. pre-signed S3 PUT URL
        resp = requests.put(
            upload_put_url,
            data=image_bytes,
            headers={"Content-Type": "image/png"},
            timeout=60,
        )
        resp.raise_for_status()
        # Return the public URL (strip query params from the pre-signed URL)
        return upload_put_url.split("?")[0]

    if upload_post_url:
        resp = requests.post(
            upload_post_url,
            files={"file": (filename, image_bytes, "image/png")},
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()["url"]

    raise RuntimeError(
        "No image upload destination configured. "
        "Set IMAGE_UPLOAD_URL or IMAGE_UPLOAD_POST_URL in your .env file, "
        "or set IMAGE_PROVIDER=mock for testing."
    )

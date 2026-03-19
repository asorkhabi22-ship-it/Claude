"""
Content generation agent powered by Claude Opus 4.6.

The agent takes your brand context and a content brief, then:
  1. Generates a compelling caption with hashtags
  2. Generates an image prompt suitable for your image generation service
  3. Returns a structured PostContent object ready for Instagram
"""

import json
import anthropic
from dataclasses import dataclass


@dataclass
class PostContent:
    caption: str
    hashtags: list[str]
    image_prompt: str
    topic: str


class ContentGenerationAgent:
    """
    Uses Claude Opus 4.6 with adaptive thinking to generate Instagram post content.
    """

    SYSTEM_PROMPT = """You are an expert social media content strategist for a marketing business.
Your job is to create compelling Instagram post content that:
- Drives engagement (likes, comments, shares, saves)
- Is authentic and on-brand
- Includes well-researched, relevant hashtags (mix of popular and niche)
- Has a clear call-to-action
- Follows current Instagram best practices (2024-2026)

Always respond with valid JSON matching the exact schema requested."""

    def __init__(self, brand_name: str, brand_description: str, target_audience: str, tone: str = "professional yet friendly"):
        self.brand_name = brand_name
        self.brand_description = brand_description
        self.target_audience = target_audience
        self.tone = tone
        self.client = anthropic.Anthropic()

    def generate_post(self, topic: str, context: str = "") -> PostContent:
        """
        Generate a complete Instagram post for a given topic.

        Args:
            topic: What this post should be about (e.g. "product launch", "Monday motivation")
            context: Optional extra context or instructions for this specific post

        Returns:
            PostContent with caption, hashtags, and image prompt
        """
        user_prompt = f"""Create an Instagram post for the following:

Brand: {self.brand_name}
Brand description: {self.brand_description}
Target audience: {self.target_audience}
Tone: {self.tone}
Post topic: {topic}
{f'Additional context: {context}' if context else ''}

Respond ONLY with a JSON object in this exact format:
{{
  "caption": "<engaging caption WITHOUT hashtags, 1-3 short paragraphs, includes a call-to-action>",
  "hashtags": ["<hashtag1>", "<hashtag2>", ...],
  "image_prompt": "<detailed prompt for an AI image generator to create the perfect visual for this post>"
}}

Rules:
- caption: 150-300 characters ideal, no hashtags in caption text
- hashtags: 8-15 hashtags, start with # symbol, mix popular (#marketing) and niche (#digitalmarketingtips)
- image_prompt: detailed, vivid, specify style (e.g. "professional photography", "flat lay", "lifestyle"), colors, mood"""

        response = self.client.messages.create(
            model="claude-opus-4-6",
            max_tokens=1024,
            thinking={"type": "adaptive"},
            system=self.SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )

        # Extract the text block (thinking blocks appear first when adaptive thinking is on)
        raw_text = next(
            block.text for block in response.content if block.type == "text"
        )

        # Strip markdown code fences if present
        raw_text = raw_text.strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.split("```")[1]
            if raw_text.startswith("json"):
                raw_text = raw_text[4:]
        raw_text = raw_text.strip()

        data = json.loads(raw_text)

        return PostContent(
            caption=data["caption"],
            hashtags=data["hashtags"],
            image_prompt=data["image_prompt"],
            topic=topic,
        )

    def build_full_caption(self, post: PostContent) -> str:
        """Combine caption + hashtags into the final Instagram caption string."""
        hashtag_line = " ".join(post.hashtags)
        return f"{post.caption}\n\n{hashtag_line}"

    def generate_week_of_posts(self, topics: list[str]) -> list[PostContent]:
        """
        Generate multiple posts at once, one per topic.

        Args:
            topics: List of topics/themes, e.g. ["Monday motivation", "Product spotlight", ...]
        """
        posts = []
        for topic in topics:
            print(f"[Agent] Generating post for topic: {topic}")
            post = self.generate_post(topic)
            posts.append(post)
        return posts

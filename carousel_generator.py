"""
Carousel Article Generator — Claude Opus 4.6 agent.

Generates multi-slide Instagram carousel posts. Ideal for:
  - Service descriptions ("Here's what we offer...")
  - Educational content ("5 tips for X")
  - Case studies / success stories
  - Step-by-step guides
  - Industry insights

Each carousel has 5–10 slides. Instagram allows up to 10 images per carousel.
"""

import json
from dataclasses import dataclass

import anthropic


@dataclass
class Slide:
    slide_number: int
    headline: str       # ≤8 words — large, bold text on the image
    body: str           # ≤30 words — supporting copy
    image_prompt: str   # Detailed prompt for the image generation service


@dataclass
class CarouselContent:
    slides: list[Slide]
    caption: str        # Overall post caption (no hashtags)
    hashtags: list[str] # 8–15 hashtags with # prefix
    topic: str


class CarouselGenerator:
    """
    Uses Claude Opus 4.6 to generate a complete Instagram carousel post.
    """

    SYSTEM_PROMPT = """You are an expert Instagram carousel content creator for a marketing business.
You create scroll-stopping carousels that educate, inspire, and drive engagement.

Best practices you follow:
- Slide 1: Bold hook that makes people WANT to swipe ("Most businesses get this wrong...")
- Slides 2-N: One focused point per slide, progressively building value
- Final slide: Clear CTA ("Save this for later", "DM us", "Follow for more")
- Each slide stands alone visually but tells a connected story
- Consistent visual style across all slides
- Short, punchy text — people read these fast

Always respond with valid JSON matching the exact schema requested."""

    def __init__(self, brand_name: str, brand_description: str, target_audience: str, tone: str):
        self.brand_name = brand_name
        self.brand_description = brand_description
        self.target_audience = target_audience
        self.tone = tone
        self.client = anthropic.Anthropic()

    def generate(self, topic: str, slide_count: int = 7, context: str = "") -> CarouselContent:
        """
        Generate a complete carousel post.

        Args:
            topic: What the carousel is about, e.g. "Our social media management service"
                   or "5 reasons your Instagram isn't growing"
            slide_count: Number of slides (5–10, default 7)
            context: Optional extra instructions for this specific carousel

        Returns:
            CarouselContent with slides, caption, and hashtags
        """
        slide_count = max(5, min(10, slide_count))  # clamp to Instagram's 2–10 limit

        prompt = f"""Create a {slide_count}-slide Instagram carousel for:

Brand: {self.brand_name}
Description: {self.brand_description}
Target audience: {self.target_audience}
Tone: {self.tone}
Carousel topic: {topic}
{f'Additional context: {context}' if context else ''}

Slide structure:
- Slide 1: Eye-catching HOOK (makes people want to swipe)
- Slides 2 to {slide_count - 1}: One key point per slide, building value
- Slide {slide_count}: Strong CTA (save, follow, DM, visit website)

Respond ONLY with this JSON:
{{
  "slides": [
    {{
      "slide_number": 1,
      "headline": "<bold hook, max 8 words>",
      "body": "<supporting copy, max 30 words>",
      "image_prompt": "<detailed visual prompt: style, composition, colors, mood>"
    }},
    ...
  ],
  "caption": "<engaging overall caption for the post, 150-300 chars, no hashtags, includes a hook and CTA>",
  "hashtags": ["#hashtag1", "#hashtag2", ...]
}}

Rules:
- headline: punchy, no fluff, max 8 words
- body: concise, one idea only, max 30 words
- image_prompt: specify visual style (e.g., "clean minimalist flat design", "vibrant lifestyle photography"),
  dominant colors, what to show — be specific so every slide looks cohesive but distinct
- hashtags: 8–15 total, mix popular and niche, relevant to the topic and brand"""

        response = self.client.messages.create(
            model="claude-opus-4-6",
            max_tokens=2048,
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
        slides = [Slide(**s) for s in data["slides"]]

        print(f"[CarouselGenerator] Generated {len(slides)}-slide carousel for: {topic}")
        return CarouselContent(
            slides=slides,
            caption=data["caption"],
            hashtags=data["hashtags"],
            topic=topic,
        )

    def build_full_caption(self, content: CarouselContent) -> str:
        """Combine caption + hashtags into the final Instagram caption."""
        return f"{content.caption}\n\n" + " ".join(content.hashtags)

    def get_image_prompts(self, content: CarouselContent) -> list[str]:
        """Return a list of image prompts, one per slide, in order."""
        return [slide.image_prompt for slide in content.slides]

"""
Reels Script Generator — Claude Opus 4.6 agent.

Instagram Reels have 3–5× the organic reach of feed posts.
This module generates complete Reels scripts with:
  - Hook (first 3 seconds — determines if people keep watching)
  - Content segments with on-screen text, voiceover, and visual direction
  - CTA (call-to-action at the end)
  - Thumbnail image prompt
  - Caption + hashtags

NOTE: This module generates scripts and metadata only.
You must supply the actual video file/URL to post_reel() in instagram_client.py.
Recommended workflow:
  1. Generate script with this module
  2. Record/produce the video using the script
  3. Upload to a public HTTPS URL
  4. Pass that URL to instagram_client.post_reel()
"""

import json
from dataclasses import dataclass

import anthropic


@dataclass
class ReelSegment:
    order: int
    duration_sec: int       # recommended duration for this segment
    on_screen_text: str     # text to display on screen (captions/titles)
    voiceover: str          # what to say out loud
    visual_direction: str   # what to show / how to film this segment


@dataclass
class ReelScript:
    hook: ReelSegment           # first 3 seconds — the most critical part
    segments: list[ReelSegment] # main content segments
    cta: ReelSegment            # final call-to-action
    total_duration_sec: int     # estimated total video length
    thumbnail_prompt: str       # image prompt for the cover/thumbnail
    caption: str                # Instagram caption (no hashtags)
    hashtags: list[str]         # 8–15 hashtags with # prefix
    topic: str

    @property
    def all_segments(self) -> list[ReelSegment]:
        """Return all segments in order: hook → content → CTA."""
        return [self.hook] + self.segments + [self.cta]


class ReelsGenerator:
    """
    Uses Claude Opus 4.6 to generate a complete Instagram Reels script.
    """

    SYSTEM_PROMPT = """You are an expert short-form video scriptwriter specializing in Instagram Reels for marketing businesses.
You understand that:
- The first 3 seconds determine if people keep watching (make it impossible to scroll past)
- On-screen text must be readable in 2-3 seconds per frame
- Voiceover should be conversational, not scripted-sounding
- Best Reels are 15-45 seconds (sweet spot for completion rate and reach)
- Strong CTAs drive follows, saves, and DMs

Always respond with valid JSON matching the exact schema requested."""

    def __init__(self, brand_name: str, brand_description: str, target_audience: str, tone: str):
        self.brand_name = brand_name
        self.brand_description = brand_description
        self.target_audience = target_audience
        self.tone = tone
        self.client = anthropic.Anthropic()

    def generate(self, topic: str, target_duration_sec: int = 30, context: str = "") -> ReelScript:
        """
        Generate a complete Reels script.

        Args:
            topic: What the Reel is about
            target_duration_sec: Target video length in seconds (15–60 recommended)
            context: Optional extra guidance

        Returns:
            ReelScript with all segments, thumbnail prompt, caption, and hashtags
        """
        target_duration_sec = max(15, min(60, target_duration_sec))

        prompt = f"""Write an Instagram Reels script for:

Brand: {self.brand_name}
Description: {self.brand_description}
Target audience: {self.target_audience}
Tone: {self.tone}
Reel topic: {topic}
Target length: ~{target_duration_sec} seconds
{f'Additional context: {context}' if context else ''}

Structure:
- Hook: First 3 seconds — must stop the scroll instantly (pattern interrupt, bold claim, or relatable statement)
- 2–4 content segments covering the main points
- CTA: Last 3–5 seconds — one clear action (follow, save, DM, visit link in bio)

Respond ONLY with this JSON:
{{
  "hook": {{
    "order": 0,
    "duration_sec": 3,
    "on_screen_text": "<bold text shown on screen>",
    "voiceover": "<what to say>",
    "visual_direction": "<how to film / what to show>"
  }},
  "segments": [
    {{
      "order": 1,
      "duration_sec": <seconds>,
      "on_screen_text": "<text on screen>",
      "voiceover": "<what to say>",
      "visual_direction": "<how to film / what to show>"
    }},
    ...
  ],
  "cta": {{
    "order": <last>,
    "duration_sec": 4,
    "on_screen_text": "<CTA text on screen>",
    "voiceover": "<CTA voiceover>",
    "visual_direction": "<how to film the CTA>"
  }},
  "thumbnail_prompt": "<detailed image prompt for the Reel cover thumbnail>",
  "caption": "<Instagram caption, 100-200 chars, no hashtags, includes hook>",
  "hashtags": ["#hashtag1", "#hashtag2", ...]
}}

Rules:
- Hook on_screen_text: 5 words max, must create instant curiosity or relatability
- Voiceover should sound natural when spoken aloud, not like marketing copy
- Visual direction: be specific (close-up, text overlay, B-roll of..., talking head, screen recording)
- Total duration_sec across all segments should sum to ~{target_duration_sec}
- hashtags: 8–15 total, mix Reels-specific (#reels, #instagramreels) + niche tags"""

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

        hook = ReelSegment(**data["hook"])
        segments = [ReelSegment(**s) for s in data["segments"]]
        cta = ReelSegment(**data["cta"])
        total = sum(s.duration_sec for s in [hook] + segments + [cta])

        print(f"[ReelsGenerator] Generated Reel script for: {topic} (~{total}s)")
        return ReelScript(
            hook=hook,
            segments=segments,
            cta=cta,
            total_duration_sec=total,
            thumbnail_prompt=data["thumbnail_prompt"],
            caption=data["caption"],
            hashtags=data["hashtags"],
            topic=topic,
        )

    def build_full_caption(self, script: ReelScript) -> str:
        """Combine caption + hashtags."""
        return f"{script.caption}\n\n" + " ".join(script.hashtags)

    def print_script(self, script: ReelScript) -> None:
        """Print the script in a readable format for filming."""
        print(f"\n{'='*60}")
        print(f"REEL SCRIPT: {script.topic}")
        print(f"Total duration: ~{script.total_duration_sec}s")
        print(f"{'='*60}\n")
        for seg in script.all_segments:
            label = "HOOK" if seg.order == 0 else ("CTA" if seg == script.cta else f"SEGMENT {seg.order}")
            print(f"[{label} — {seg.duration_sec}s]")
            print(f"  ON SCREEN: {seg.on_screen_text}")
            print(f"  VOICEOVER: {seg.voiceover}")
            print(f"  VISUAL:    {seg.visual_direction}")
            print()
        print(f"THUMBNAIL PROMPT:\n  {script.thumbnail_prompt}\n")
        print(f"CAPTION:\n  {script.caption}\n")
        print(f"HASHTAGS:\n  {' '.join(script.hashtags)}\n")

"""
Trending Topics Scout — Claude Opus 4.6 with web_search.

Runs weekly (Monday morning, before the calendar is regenerated).
Searches the web for trending topics relevant to your brand and niche,
then returns a curated list of topic suggestions to feed into CalendarPlanner.

This ensures your content stays current and capitalizes on viral trends
before they peak.
"""

import json

import anthropic


class TrendingAgent:
    """
    Uses Claude Opus 4.6 with the web_search tool to find trending topics.
    """

    SYSTEM_PROMPT = """You are a social media trend researcher for a marketing business.
Your job is to find trending topics, viral content ideas, and relevant news
that the brand can leverage for Instagram content this week.

Focus on:
- Topics the target audience actually cares about right now
- Trends with staying power (not just 24-hour viral moments)
- Educational angles that let the brand add value to trending conversations
- Avoid anything controversial or brand-unsafe

Always verify trends with web searches before recommending them.
Respond with valid JSON when asked for the final list."""

    def __init__(
        self,
        brand_name: str,
        brand_description: str,
        target_audience: str,
        niche_keywords: list[str] | None = None,
    ):
        self.brand_name = brand_name
        self.brand_description = brand_description
        self.target_audience = target_audience
        # Keywords to focus the trend search, e.g. ["social media marketing", "small business", "Instagram growth"]
        self.niche_keywords = niche_keywords or ["marketing", "social media", "business growth"]
        self.client = anthropic.Anthropic()

    def fetch_trends(self, count: int = 8) -> list[str]:
        """
        Search the web for trending topics and return a curated list.

        Args:
            count: Number of topic suggestions to return (default: 8)

        Returns:
            List of topic strings ready to pass to CalendarPlanner
        """
        keywords_str = ", ".join(self.niche_keywords)

        prompt = f"""You are researching trending topics for {self.brand_name}'s Instagram content this week.

Brand: {self.brand_name}
Description: {self.brand_description}
Target audience: {self.target_audience}
Niche keywords: {keywords_str}

Use the web_search tool to:
1. Search for "{keywords_str} trends {self._current_month()}"
2. Search for "Instagram content ideas {self._current_month()} {self.niche_keywords[0]}"
3. Search for "viral marketing content this week"
4. Search for any relevant industry news or events happening this week

After your research, return ONLY a JSON array of {count} trending topic suggestions:
[
  "Topic suggestion 1 — specific enough to write a post about",
  "Topic suggestion 2",
  ...
]

Each topic should:
- Be specific enough to generate a focused Instagram post
- Be relevant to {self.target_audience}
- Capitalize on something currently trending or timely
- Be brand-safe and appropriate for a professional marketing account
- Suggest the best format in parentheses if obvious, e.g. "(carousel)" or "(reel)"

Return ONLY the JSON array, no other text."""

        messages = [{"role": "user", "content": prompt}]

        # Agentic loop — Claude searches the web then returns the JSON list
        while True:
            response = self.client.messages.create(
                model="claude-opus-4-6",
                max_tokens=2048,
                system=self.SYSTEM_PROMPT,
                tools=[{"type": "web_search_20260209", "name": "web_search"}],
                messages=messages,
            )

            if response.stop_reason == "end_turn":
                # Claude is done — extract the JSON
                raw_text = next(
                    (b.text for b in response.content if b.type == "text"), ""
                ).strip()
                if raw_text.startswith("```"):
                    raw_text = raw_text.split("```")[1]
                    if raw_text.startswith("json"):
                        raw_text = raw_text[4:]
                raw_text = raw_text.strip()

                topics = json.loads(raw_text)
                print(f"[TrendingAgent] Found {len(topics)} trending topics")
                for i, t in enumerate(topics, 1):
                    print(f"  {i}. {t}")
                return topics

            # Feed web search results back into the loop
            messages.append({"role": "assistant", "content": response.content})

            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    # web_search results are returned automatically by the API
                    # We just pass them back as tool_result blocks
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": "Search results returned by the API.",
                    })

            if tool_results:
                messages.append({"role": "user", "content": tool_results})
            else:
                break

        return []

    @staticmethod
    def _current_month() -> str:
        from datetime import date
        return date.today().strftime("%B %Y")

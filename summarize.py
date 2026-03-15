#!/usr/bin/env python3
"""
Finance Newsletter Summarizer
Takes fetched newsletter corpus and generates a sharp, Cochrane-style brief
using the Claude API.
"""
import json
import os
import sys
from datetime import datetime

import requests


ANTHROPIC_API_VERSION = "2023-06-01"
AI_GATEWAY_URL = "https://ai-gateway.happycapy.ai/api/v1/chat/completions"
_ANTHROPIC_BASE = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1").rstrip("/")
ANTHROPIC_API_URL = f"{_ANTHROPIC_BASE}/messages"

SYSTEM_PROMPT = """You are writing a daily finance research brief for an academic economist.
Your style mirrors John Cochrane: direct, theoretically precise, skeptical of conventional
policy narratives, focused on identifying the deep structural question behind each news story.
You do not repeat facts — you identify what a fact implies. You do not write summaries —
you write arguments.

Format rules:
- The whole brief must be readable in under 10 minutes
- Use headers but keep them short
- Research ideas: 3-5 ideas maximum, each ~120 words. Lead with the puzzle or contradiction.
  Ask the question a doctoral student could actually work on. No vague "future research needed" endings.
- Market snapshot: one tight table, no commentary beyond what moves the needle
- News section: 2-3 sentences per story. What happened, what it implies for pricing/policy/structure.
  Skip noise, keep signal.
- One-liners for minor stories at the end
- Never use phrases like "it is worth noting", "this is a reminder that", or "time will tell"
"""

USER_TEMPLATE = """Today is {date}. Here is the raw content of finance newsletters received in
the past 24 hours. Produce the daily finance brief.

{corpus}
"""


def call_claude(corpus_text, date_str):
    user_message = USER_TEMPLATE.format(date=date_str, corpus=corpus_text)

    # Prefer HappyCapy AI Gateway (no separate Anthropic key needed)
    gateway_key = os.environ.get("AI_GATEWAY_API_KEY")
    if gateway_key:
        headers = {
            "Authorization": f"Bearer {gateway_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "anthropic/claude-sonnet-4.6",
            "max_tokens": 2500,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        }
        resp = requests.post(AI_GATEWAY_URL, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    # Fallback: direct Anthropic API
    api_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
    if not api_key:
        raise ValueError("Set AI_GATEWAY_API_KEY (HappyCapy) or ANTHROPIC_API_KEY.")
    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_API_VERSION,
        "content-type": "application/json",
    }
    payload = {
        "model": "claude-opus-4-6",
        "max_tokens": 2500,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_message}],
    }
    resp = requests.post(ANTHROPIC_API_URL, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    return resp.json()["content"][0]["text"]


def build_corpus_text(newsletters, max_total_chars=40000):
    """Concatenate newsletters into a single corpus string for the LLM."""
    parts = []
    total = 0
    for nl in newsletters:
        section = (
            f"--- SOURCE: {nl['from']} | {nl['subject']} | {nl['date']} ---\n"
            f"{nl['text']}\n"
        )
        if total + len(section) > max_total_chars:
            break
        parts.append(section)
        total += len(section)
    return "\n".join(parts)


def main():
    # Read newsletter corpus from stdin or file argument
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            data = json.load(f)
    else:
        data = json.load(sys.stdin)

    newsletters = data.get("newsletters", [])
    fetched_at = data.get("fetched_at", datetime.now().isoformat())
    date_str = fetched_at[:10]

    if not newsletters:
        print("No newsletters found.", file=sys.stderr)
        sys.exit(1)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}] Summarizing {len(newsletters)} newsletters...",
          file=sys.stderr)

    corpus = build_corpus_text(newsletters)
    brief = call_claude(corpus, date_str)

    # Add metadata header
    sources = ", ".join(
        nl["from"].split("<")[0].strip().strip('"') for nl in newsletters
    )
    header = f"# Daily Finance Brief — {date_str}\n*Sources: {sources}*\n\n"

    output = header + brief

    print(output)


if __name__ == "__main__":
    main()

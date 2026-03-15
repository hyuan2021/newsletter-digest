#!/usr/bin/env python3
"""
Finance Newsletter Fetcher
Searches Gmail for finance newsletters and extracts clean text.
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from html.parser import HTMLParser


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ["script", "style"]:
            self.skip = True

    def handle_endtag(self, tag):
        if tag in ["script", "style"]:
            self.skip = False
        if tag in ["p", "br", "div", "h1", "h2", "h3", "h4", "li", "tr"]:
            self.text.append("\n")

    def handle_data(self, data):
        if not self.skip:
            t = data.strip()
            if t:
                self.text.append(t + " ")

    def get_text(self):
        raw = "".join(self.text)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        raw = re.sub(r" +", " ", raw)
        return raw.strip()


def run_gog(args, env):
    """Run a gog CLI command and return parsed JSON output."""
    gog_bin = os.path.expanduser(env.get("GOG_BIN", "~/bin/gog"))
    result = subprocess.run(
        [gog_bin] + args,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        print(f"[gog error] {result.stderr.strip()}", file=sys.stderr)
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def get_gog_env(config_dir, keyring_password, account_email):
    env = os.environ.copy()
    env["XDG_CONFIG_HOME"] = config_dir
    env["GOG_KEYRING_PASSWORD"] = keyring_password
    env["GOG_ACCOUNT"] = account_email
    return env


def search_newsletters(env, lookback_days=1):
    """
    Search Gmail for finance newsletters from the past N days.
    On Monday, looks back 3 days (to cover the weekend).
    """
    today = datetime.now()
    if today.weekday() == 0:  # Monday
        lookback_days = 3

    time_filter = f"newer_than:{lookback_days}d"

    senders = [
        "bloomberg.com",
        "morningbrew.com",
        "sherwoodmedia.com",
        "ft.com",
        "wsj.com",
        "economist.com",
        "seekingalpha.com",
        "barrons.com",
        "cnbc.com",
        "marketwatch.com",
    ]

    keywords = [
        "newsletter", "brief", "morning", "evening", "digest",
        "market", "stocks", "finance", "economy", "investing",
    ]

    sender_query = " OR ".join(f"from:{s}" for s in senders)
    keyword_query = " OR ".join(f'subject:"{k}"' for k in keywords)

    # Two passes: known senders + keyword fallback
    queries = [
        f"{time_filter} ({sender_query})",
        f"{time_filter} label:\"finance newsletter\"",
        f"{time_filter} ({keyword_query})",
    ]

    seen_ids = set()
    all_messages = []

    for query in queries:
        data = run_gog(
            ["gmail", "messages", "search", query, "--max", "30",
             "--include-body", "--json"],
            env,
        )
        if not data:
            continue
        for msg in data.get("messages", []):
            if msg["id"] not in seen_ids:
                seen_ids.add(msg["id"])
                all_messages.append(msg)

    return all_messages


def extract_text(html_body, max_chars=6000):
    parser = TextExtractor()
    parser.feed(html_body)
    text = parser.get_text()
    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[truncated]"
    return text


def build_newsletter_corpus(messages):
    """Convert raw messages to structured newsletter objects."""
    newsletters = []
    skip_subjects = [
        "subscribed", "verify your email", "confirm", "welcome",
        "unsubscribe", "password", "invoice",
    ]
    for msg in messages:
        subject = msg.get("subject", "").lower()
        if any(s in subject for s in skip_subjects):
            continue
        body = msg.get("body", "")
        text = extract_text(body) if body else ""
        if len(text) < 200:  # Skip near-empty emails
            continue
        newsletters.append({
            "id": msg["id"],
            "from": msg.get("from", ""),
            "subject": msg.get("subject", ""),
            "date": msg.get("date", ""),
            "text": text,
        })
    return newsletters


def main():
    # Configuration
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_dir = os.path.join(script_dir, "gogconfig")
    keyring_password = os.environ.get("GOG_KEYRING_PASSWORD", "")
    account_email = os.environ.get("GOG_ACCOUNT", "")

    env = get_gog_env(config_dir, keyring_password, account_email)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}] Searching for newsletters...",
          file=sys.stderr)

    messages = search_newsletters(env)
    newsletters = build_newsletter_corpus(messages)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}] Found {len(newsletters)} newsletters.",
          file=sys.stderr)

    output = {
        "fetched_at": datetime.now().isoformat(),
        "account": account_email,
        "count": len(newsletters),
        "newsletters": newsletters,
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

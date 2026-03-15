#!/usr/bin/env python3
"""
Notion Publisher
Converts a markdown brief file into Notion blocks and creates a subpage
under the Daily News Digest parent page.
"""
import json
import os
import re
import sys
from datetime import datetime

import requests

NOTION_VERSION = "2025-09-03"
NOTION_API = "https://api.notion.com/v1"

# Parent page for all daily briefs — set via env var or .notion/parent_page_id
# This should be the Notion page ID of your "Daily News Digest" page.
# Find the ID in the page URL: notion.so/Page-Title-{PAGE_ID}
DIGEST_PARENT_PAGE_ID = os.environ.get("NOTION_PARENT_PAGE_ID", "")


# ---------------------------------------------------------------------------
# Notion API helpers
# ---------------------------------------------------------------------------

def notion_headers(api_key):
    return {
        "Authorization": f"Bearer {api_key}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def create_page(api_key, parent_page_id, title, children=None):
    payload = {
        "parent": {"page_id": parent_page_id},
        "properties": {
            "title": {"title": [{"text": {"content": title}}]}
        },
    }
    if children:
        payload["children"] = children[:100]  # API limit: 100 per request
    resp = requests.post(
        f"{NOTION_API}/pages",
        headers=notion_headers(api_key),
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def append_blocks(api_key, block_id, children):
    """Append blocks in batches of 100 (API limit)."""
    for i in range(0, len(children), 100):
        batch = children[i:i + 100]
        resp = requests.patch(
            f"{NOTION_API}/blocks/{block_id}/children",
            headers=notion_headers(api_key),
            json={"children": batch},
            timeout=30,
        )
        resp.raise_for_status()


# ---------------------------------------------------------------------------
# Markdown → Notion block converter
# ---------------------------------------------------------------------------

def rich_text(text):
    """
    Parse inline markdown (bold, italic) into Notion rich_text array.
    Splits on **bold** and *italic* markers.
    """
    if not text:
        return []
    parts = []
    # Pattern: **bold**, *italic*, or plain text
    pattern = re.compile(r'(\*\*(.+?)\*\*|\*(.+?)\*|([^*]+))')
    for m in pattern.finditer(text):
        if m.group(2):  # **bold**
            parts.append({
                "type": "text",
                "text": {"content": m.group(2)},
                "annotations": {"bold": True},
            })
        elif m.group(3):  # *italic*
            parts.append({
                "type": "text",
                "text": {"content": m.group(3)},
                "annotations": {"italic": True},
            })
        elif m.group(4):  # plain
            content = m.group(4)
            if content:
                parts.append({"type": "text", "text": {"content": content}})
    return parts


def split_long_text(text, max_len=1900):
    """Split text that exceeds Notion's 2000-char block limit."""
    if len(text) <= max_len:
        return [text]
    chunks = []
    while text:
        if len(text) <= max_len:
            chunks.append(text)
            break
        # Split at last space before limit
        cut = text.rfind(' ', 0, max_len)
        if cut == -1:
            cut = max_len
        chunks.append(text[:cut])
        text = text[cut:].lstrip()
    return chunks


def paragraph_block(text):
    """Create paragraph block(s), splitting at 2000 chars if needed."""
    blocks = []
    for chunk in split_long_text(text):
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": rich_text(chunk)},
        })
    return blocks


def heading_block(text, level=2):
    htype = f"heading_{level}"
    # Strip leading #s if present
    text = re.sub(r'^#+\s*', '', text).strip()
    return {
        "object": "block",
        "type": htype,
        htype: {"rich_text": rich_text(text)},
    }


def bullet_block(text):
    return {
        "object": "block",
        "type": "bulleted_list_item",
        "bulleted_list_item": {"rich_text": rich_text(text)},
    }


def divider_block():
    return {"object": "block", "type": "divider", "divider": {}}


def table_blocks(lines):
    """
    Convert markdown table lines to a Notion table block.
    lines: list of raw '| col | col |' strings
    """
    rows = []
    for line in lines:
        if re.match(r'^\|[-| :]+\|$', line.strip()):
            continue  # skip separator row
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        rows.append(cells)

    if not rows:
        return []

    col_count = max(len(r) for r in rows)
    # Pad rows to same width
    padded = [r + [''] * (col_count - len(r)) for r in rows]

    table_row_blocks = []
    for row in padded:
        cells = [[{"type": "text", "text": {"content": cell}}] for cell in row]
        table_row_blocks.append({
            "type": "table_row",
            "table_row": {"cells": cells},
        })

    return [{
        "object": "block",
        "type": "table",
        "table": {
            "table_width": col_count,
            "has_column_header": True,
            "has_row_header": False,
            "children": table_row_blocks,
        },
    }]


def md_to_notion_blocks(md_text):
    """
    Convert markdown string to a list of Notion block dicts.
    Handles: h1/h2/h3, bold, italic, bullets, dividers, tables, paragraphs.
    """
    blocks = []
    lines = md_text.split('\n')
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip page title (h1) — used as the Notion page title instead
        if stripped.startswith('# ') and not stripped.startswith('## '):
            i += 1
            continue

        # H2
        if stripped.startswith('## '):
            blocks.append(heading_block(stripped[3:].strip(), level=2))
            i += 1
            continue

        # H3
        if stripped.startswith('### '):
            blocks.append(heading_block(stripped[4:].strip(), level=3))
            i += 1
            continue

        # Divider
        if stripped in ('---', '***', '___'):
            blocks.append(divider_block())
            i += 1
            continue

        # Table — collect consecutive table lines
        if stripped.startswith('|'):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                table_lines.append(lines[i].strip())
                i += 1
            blocks.extend(table_blocks(table_lines))
            continue

        # Bullet list
        if stripped.startswith('- ') or stripped.startswith('* '):
            blocks.append(bullet_block(stripped[2:].strip()))
            i += 1
            continue

        # Numbered list (1. 2. etc.)
        m = re.match(r'^\d+\.\s+(.*)', stripped)
        if m:
            blocks.append(bullet_block(m.group(1)))
            i += 1
            continue

        # Non-empty paragraph
        if stripped:
            blocks.extend(paragraph_block(stripped))
            i += 1
            continue

        # Empty line — skip
        i += 1

    return blocks


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def load_api_key():
    # Try workspace-local first, then /tmp fallback
    paths = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), ".notion", "api_key"),
        "/tmp/notion-config/api_key",
        os.path.expanduser("~/.config/notion/api_key"),
    ]
    env_key = os.environ.get("NOTION_API_KEY", "")
    if env_key:
        return env_key
    for p in paths:
        if os.path.exists(p):
            return open(p).read().strip()
    raise ValueError("Notion API key not found. Set NOTION_API_KEY or store in .notion/api_key")


def main():
    # Accept brief file path as argument, or read from stdin
    if len(sys.argv) > 1:
        brief_path = sys.argv[1]
        with open(brief_path) as f:
            md_text = f.read()
    else:
        md_text = sys.stdin.read()

    api_key = load_api_key()
    date_str = datetime.now().strftime("%Y-%m-%d")

    # Extract title from first H1 line, fall back to dated title
    title_match = re.search(r'^# (.+)$', md_text, re.MULTILINE)
    page_title = title_match.group(1).strip() if title_match else f"Finance Brief — {date_str}"

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Converting markdown to Notion blocks...", file=sys.stderr)
    blocks = md_to_notion_blocks(md_text)
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {len(blocks)} blocks generated.", file=sys.stderr)

    # Create the subpage with first batch of blocks
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Creating Notion page: \"{page_title}\"...", file=sys.stderr)
    page = create_page(api_key, DIGEST_PARENT_PAGE_ID, page_title, children=blocks[:100])
    page_id = page["id"]
    page_url = page.get("url", "")

    # Append remaining blocks if more than 100
    if len(blocks) > 100:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Appending {len(blocks) - 100} additional blocks...", file=sys.stderr)
        append_blocks(api_key, page_id, blocks[100:])

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Published to Notion.", file=sys.stderr)
    print(page_url)


if __name__ == "__main__":
    main()

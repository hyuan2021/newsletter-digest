#!/bin/bash
# =============================================================================
# Finance Newsletter Digest - Daily Runner
# =============================================================================
# Usage:
#   ./run_digest.sh                          # print to stdout
#   ./run_digest.sh --email                  # email summary to yourself
#   ./run_digest.sh --save                   # save to outputs/ with date
#   ./run_digest.sh --notion                 # publish to Notion
#   ./run_digest.sh --email --save --notion  # all three
#
# Cron example (every weekday at 9 AM):
#   0 9 * * 1-5 /path/to/run_digest.sh --email --save --notion >> /tmp/digest.log 2>&1
# On Monday, the script automatically looks back 3 days to cover the weekend.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_DIR="$(dirname "$SCRIPT_DIR")"
OUTPUT_DIR="$WORKSPACE_DIR/outputs"
DATE=$(date +%Y-%m-%d)
LOG_PREFIX="[$(date '+%Y-%m-%d %H:%M:%S')]"

# ---------- Configuration (edit these) ----------
# Set GOG_ACCOUNT and GOG_KEYRING_PASSWORD in your .env file or environment
export GOG_ACCOUNT="${GOG_ACCOUNT:-}"
export GOG_KEYRING_PASSWORD="${GOG_KEYRING_PASSWORD:-}"
export XDG_CONFIG_HOME="$SCRIPT_DIR/gogconfig"

# Claude API key (set in environment or .env file)
if [ -f "$SCRIPT_DIR/.env" ]; then
    # shellcheck source=/dev/null
    source "$SCRIPT_DIR/.env"
fi

export ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}"

# Notion API key (optional — only needed for --notion flag)
export NOTION_API_KEY="${NOTION_API_KEY:-}"

# Gog binary
GOG_BIN="${GOG_BIN:-$HOME/bin/gog}"

# -------------------------------------------------

EMAIL_MODE=false
SAVE_MODE=false
NOTION_MODE=false

for arg in "$@"; do
    case $arg in
        --email)  EMAIL_MODE=true ;;
        --save)   SAVE_MODE=true ;;
        --notion) NOTION_MODE=true ;;
    esac
done

echo "$LOG_PREFIX Starting finance newsletter digest..." >&2

# Step 1: Fetch newsletters
CORPUS_FILE=$(mktemp /tmp/newsletters_XXXXXX.json)
trap 'rm -f "$CORPUS_FILE"' EXIT

echo "$LOG_PREFIX Fetching newsletters from Gmail..." >&2
python3 "$SCRIPT_DIR/fetch_newsletters.py" > "$CORPUS_FILE"

COUNT=$(python3 -c "import json; d=json.load(open('$CORPUS_FILE')); print(d['count'])" 2>/dev/null || echo 0)
echo "$LOG_PREFIX Found $COUNT newsletters." >&2

if [ "$COUNT" -eq 0 ]; then
    echo "$LOG_PREFIX No newsletters found. Exiting." >&2
    exit 0
fi

# Step 2: Generate summary via Claude
echo "$LOG_PREFIX Generating summary with Claude..." >&2
BRIEF=$(python3 "$SCRIPT_DIR/summarize.py" "$CORPUS_FILE")

# Step 3: Save to file (required for Notion publish; always write to temp if not saving)
OUTPUT_FILE="$OUTPUT_DIR/daily_brief_${DATE}.md"
if [ "$SAVE_MODE" = true ]; then
    echo "$BRIEF" > "$OUTPUT_FILE"
    echo "$LOG_PREFIX Saved to $OUTPUT_FILE" >&2
else
    # Write to temp for Notion step (cleaned up on EXIT)
    TEMP_BRIEF=$(mktemp /tmp/brief_XXXXXX.md)
    trap 'rm -f "$CORPUS_FILE" "$TEMP_BRIEF"' EXIT
    echo "$BRIEF" > "$TEMP_BRIEF"
    OUTPUT_FILE="$TEMP_BRIEF"
fi

# Step 4: Publish to Notion
if [ "$NOTION_MODE" = true ]; then
    echo "$LOG_PREFIX Publishing to Notion..." >&2
    NOTION_URL=$(python3 "$SCRIPT_DIR/notion_publish.py" "$OUTPUT_FILE" 2>&1 | tail -1)
    echo "$LOG_PREFIX Notion page: $NOTION_URL" >&2
fi

# Step 5: Email the summary
if [ "$EMAIL_MODE" = true ]; then
    echo "$LOG_PREFIX Sending email..." >&2
    SUBJECT="Finance Brief — $DATE"
    echo "$BRIEF" | "$GOG_BIN" gmail send \
        --to "$GOG_ACCOUNT" \
        --subject "$SUBJECT" \
        --body-file -
    echo "$LOG_PREFIX Email sent to $GOG_ACCOUNT" >&2
fi

# Step 6: Print to stdout
echo "$BRIEF"
echo "$LOG_PREFIX Done." >&2

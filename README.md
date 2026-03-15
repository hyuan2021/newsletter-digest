# Finance Newsletter Digest

Fetches today's finance newsletters from Gmail, generates a sharp 10-minute
research brief via Claude (Cochrane-style), and publishes to Notion.

```
newsletter-digest/
├── fetch_newsletters.py   # Gmail search + HTML text extraction
├── summarize.py           # Claude API call (Cochrane-style prompt)
├── notion_publish.py      # Markdown → Notion blocks publisher
├── run_digest.sh          # Main runner — fetch → summarize → save/email/notion
├── gogconfig/             # Gmail OAuth tokens (created during setup)
├── .env.example           # Config template — copy to .env and fill in
└── README.md
```

---

## How It Works

```
run_digest.sh
  └── fetch_newsletters.py   →  pulls Gmail, extracts text  →  corpus.json
  └── summarize.py           →  sends to Claude API         →  brief.md
  └── notion_publish.py      →  publishes brief as Notion subpage
```

The fetcher searches for newsletters from Bloomberg, Morning Brew, FT, Sherwood,
WSJ, Barron's, CNBC, MarketWatch, and any `label:finance newsletter` Gmail label.
On Mondays it automatically looks back 3 days to cover the weekend.

---

## Usage

```bash
# Print brief to terminal
./run_digest.sh

# Save to ../outputs/daily_brief_YYYY-MM-DD.md
./run_digest.sh --save

# Email the brief to yourself
./run_digest.sh --email

# Publish to Notion
./run_digest.sh --notion

# All three
./run_digest.sh --email --save --notion
```

---

## Full Setup Guide

### What you need

| Item | Purpose | Cost |
|------|---------|------|
| Dedicated Gmail account | Subscribe to newsletters | Free |
| Google Cloud project | OAuth credentials for `gog` | Free |
| Anthropic API key | Claude generates the brief | ~$0.10–0.50/day |
| Notion account | Stores daily briefs | Free |
| Python 3.9+ with `requests` | Runs the scripts | Free |

---

### Step 1 — Create a dedicated Gmail account

Register a new Gmail at accounts.google.com specifically for newsletters.
Keeping it separate from your main inbox makes search more reliable.

---

### Step 2 — Subscribe to finance newsletters

Use your new Gmail to subscribe to any of these (all supported out of the box):

- Bloomberg Newsletters — bloomberg.com/account/newsletters (Matt Levine's
  Money Stuff is especially good for research ideas)
- Morning Brew — morningbrew.com
- Financial Times — ft.com
- WSJ — wsj.com
- Sherwood / The Wrap — sherwood.news

Wait at least one day before testing so there is content to fetch.

---

### Step 3 — Get an Anthropic API key

1. Sign up at console.anthropic.com
2. Go to API Keys → Create Key
3. Name it (e.g. `newsletter-digest`) and copy the key

New accounts have free credits. Daily usage with `claude-opus-4-6` is typically
$0.10–$0.30. You can switch to `claude-haiku-4-5` in `summarize.py` to cut cost
~10x at some loss of depth.

---

### Step 4 — Install gog

`gog` is the CLI tool that reads your Gmail via OAuth.

**Linux / HappyCapy:**
```bash
mkdir -p ~/bin
curl -L https://github.com/steipete/gogcli/releases/latest/download/gogcli_linux_amd64.tar.gz | tar xz
mv gog ~/bin/ && chmod +x ~/bin/gog
```

**macOS:**
```bash
brew install steipete/tap/gogcli
```

---

### Step 5 — Create a Google Cloud OAuth client

This authorizes `gog` to read your Gmail.

1. Go to console.cloud.google.com and create a new project
2. Enable the Gmail API: left menu → API & Services → Library → search
   "Gmail API" → Enable
3. Create credentials: API & Services → Credentials → Create Credentials
   → OAuth client ID → Desktop app → Download JSON
4. Set up the OAuth consent screen if prompted:
   - User type: External
   - Add your newsletter Gmail address as a test user

---

### Step 6 — Authenticate Gmail with gog

```bash
cd newsletter-digest

# Tell gog where to store its config
export XDG_CONFIG_HOME=./gogconfig
mkdir -p ./gogconfig

# Import your OAuth credentials JSON (downloaded in Step 5)
~/bin/gog auth configure-app --credentials /path/to/client_secret_xxx.json

# Start the OAuth flow
export GOG_KEYRING_PASSWORD=choose-any-password-here
~/bin/gog auth add your-newsletter@gmail.com --services gmail --manual
```

gog prints a URL. Open it in a browser, approve access, then copy the
redirect URL from the address bar (starts with `localhost:...`) and paste
it back into the terminal.

You will see: `Successfully authenticated`

Remember your `GOG_KEYRING_PASSWORD` — you will put it in `.env`.

> **Token persistence:** The OAuth tokens are stored in `gogconfig/`.
> Copy this folder to `newsletter-digest/gogconfig/` so they survive
> session restarts. They typically last months.

---

### Step 7 — Set up Notion

**Create the parent page:**

1. In Notion, create a new page (e.g. "Daily Finance Brief")
2. Copy the page ID from its URL:
   `notion.so/Page-Title-{PAGE_ID}` — the ID is the 32-character hex string

**Create a Notion integration:**

1. Go to notion.so/profile/integrations → New integration
2. Name it (e.g. `newsletter-digest`), enable Read + Update + Insert content
3. Copy the Internal Integration Token (starts with `ntn_`)

**Connect the integration to your page:**

1. Open your "Daily Finance Brief" page in Notion
2. Click "..." (top right) → "Connect to" → select your integration

---

### Step 8 — Configure .env

```bash
cp .env.example .env
```

Open `.env` and fill in all values:

```
ANTHROPIC_API_KEY=sk-ant-...          # Step 3
GOG_ACCOUNT=your-newsletter@gmail.com # Step 1
GOG_KEYRING_PASSWORD=your-password    # Step 6
NOTION_API_KEY=ntn_...                # Step 7
NOTION_PARENT_PAGE_ID=32-char-id      # Step 7
```

---

### Step 9 — Run it

```bash
chmod +x run_digest.sh

# First test — prints to terminal only
./run_digest.sh

# Full run — save + push to Notion
./run_digest.sh --save --notion
```

If successful you will see:
```
[fetch] Found 5 newsletters (2026-03-14)
[summarize] Generating brief via Claude...
[notion] Published: Daily Finance Brief March 14 2026
[done] Brief saved to ../outputs/daily_brief_2026-03-14.md
```

---

## Automate with Cron

Every weekday at 9:00 AM:

```bash
crontab -e
# Add:
0 9 * * 1-5 cd /path/to/newsletter-digest && ./run_digest.sh --save --notion >> /tmp/digest.log 2>&1
```

---

## Customization

**Add newsletter sources** — edit `fetch_newsletters.py`:
```python
senders = [
    "bloomberg.com",
    "ft.com",
    # add any sender domain
]
```

**Change writing style** — edit `summarize.py` → `SYSTEM_PROMPT`.
The default produces a Cochrane-style brief: direct, theoretically precise,
skeptical of policy narratives. Replace with any style you want.

**Reduce cost** — in `summarize.py`, change `claude-opus-4-6` to
`claude-haiku-4-5` for ~10x cheaper output.

---

## Troubleshooting

**0 newsletters found** — test Gmail access directly:
```bash
export XDG_CONFIG_HOME=./gogconfig GOG_KEYRING_PASSWORD=your-password
~/bin/gog gmail messages search "from:bloomberg.com" --max 5 --json
```

**`oauth2: disabled_client`** — go to Google Cloud Console → Credentials →
your OAuth client → confirm it is enabled.

**Notion page not created** — check that the integration is connected to the
target page, and that `NOTION_PARENT_PAGE_ID` in `.env` is correct.

**OAuth tokens expired** — re-run Step 6 (`gog auth add`). Everything else
stays the same.

---

## Re-authenticating Gmail

```bash
export XDG_CONFIG_HOME=./gogconfig
export GOG_KEYRING_PASSWORD=your-keyring-password
~/bin/gog auth add your@gmail.com --services gmail --manual
```

---

## Architecture Notes

- `fetch_newsletters.py` runs three Gmail search passes (known senders,
  labels, subject keywords) with deduplication — newsletters are caught
  even if they come from an unknown domain.
- `summarize.py` caps the corpus at 40,000 chars before sending to Claude,
  prioritizing the most recent newsletters.
- `notion_publish.py` converts markdown to Notion blocks with 100-block
  batching and supports tables, bold/italic inline, dividers.
- Email sending uses `gog gmail send` — no separate SMTP setup needed.

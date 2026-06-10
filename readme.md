# tg_parser

Telegram channel parser: reads channels via Pyrogram, filters messages by user rules, writes results to Google Sheets.

Runs on **GitHub Actions** on a schedule (every 4 hours) — no separate server required.

## Architecture

```
main.py
  └── utils/telegram_parser.py   # parsing logic (main + teacher)
        ├── utils/config.py      # env / secrets
        └── utils/gs_editor.py   # Google Sheets (Aiogoogle)
```

Two parser modes run sequentially in one job:

| Mode    | Source spreadsheet | Destination spreadsheet | Position label              |
|---------|-------------------|-------------------------|-----------------------------|
| main    | `SS_ID_FROM`      | `SS_ID_TO`              | Python developer (AI Engineer) |
| teacher | `SS_ID_FROM_T`    | `SS_ID_TO_T`            | English teacher             |

Sessions (5 Telegram accounts) are stored in the `sessions` sheet of `SS_ID_FROM`.

## GitHub Secrets

Add these in **Settings → Secrets and variables → Actions → Secrets**:

| Secret             | Description                                      |
|--------------------|--------------------------------------------------|
| `SS_ID_FROM`       | Spreadsheet ID — main parser source              |
| `SS_ID_FROM_T`     | Spreadsheet ID — teacher parser source           |
| `SS_ID_TO`         | Spreadsheet ID — main parser destination         |
| `SS_ID_TO_T`       | Spreadsheet ID — teacher parser destination      |
| `SERVICE_ACCOUNT`  | Full JSON from `service_account.json` (one line) |

### SERVICE_ACCOUNT format

Copy the entire contents of `service_account.json` into the secret as a single JSON object:

```json
{"type":"service_account","project_id":"...","private_key_id":"...","private_key":"-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n","client_email":"...@....iam.gserviceaccount.com",...}
```

The `\n` in `private_key` must be preserved (GitHub Secrets handle this correctly when pasted as raw JSON).

## Optional Variables

**Settings → Secrets and variables → Actions → Variables**:

| Variable               | Default | Description                          |
|------------------------|---------|--------------------------------------|
| `CHANNELS_PER_RUN`     | `20`    | Max channels per parser per run      |
| `PARSER_PAUSE_SECONDS` | `120`   | Pause between main and teacher runs  |

## GitHub Actions — minutes budget

| Plan / repo type        | Minutes/month |
|-------------------------|---------------|
| Private repo (Free)     | **2 000**     |
| Private repo (Pro)      | 3 000         |
| **Public repo**         | **Unlimited** |

Important nuances:

- **Run Python directly** (as in this workflow) — do not build/pull Docker on each schedule run. That saves ~3–5 min per run.
- **Scheduled runs**: 6 times/day × 30 days ≈ **180 runs/month**.
- **Estimated runtime** per run: ~15–40 min depending on `CHANNELS_PER_RUN` and channel count (sleep 15–30 s between channels + Google Sheets API calls).
- **Private repo math**: 180 × 25 min ≈ 4 500 min — exceeds the 2 000 min free quota. Options:
  1. Make the repo **public** (unlimited minutes for standard runners).
  2. Lower `CHANNELS_PER_RUN` (e.g. 10–15) to keep jobs under ~10 min.
  3. Run less often (e.g. every 6–8 hours).
  4. Use a **self-hosted runner** (free, runs on your machine/VPS).
- **Concurrency**: workflow uses `concurrency: tg-parser` so a new run waits if the previous one is still running (avoids `AUTH_KEY_DUPLICATED` from parallel sessions).
- **Scheduled workflow delay**: GitHub may delay cron jobs by 5–15 min under load.
- **Inactive repos**: scheduled workflows are disabled after 60 days without commits (push to re-enable).

### Recommended settings (private repo, 300 channels, every 4 h)

```
CHANNELS_PER_RUN=15
```

With `pars_unix` scheduling in Google Sheets, channels are spread over time — not all 300 run every cycle.

## Local run

```bash
cp .env.example .env
# fill in SS_ID_* values and add service_account.json to project root

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Without `.env`, you will get: `Missing required environment variable: SS_ID_FROM`.

Alternatively set env vars in PyCharm: **Run → Edit Configurations → Environment variables**.

## Docker (optional, local testing)

```bash
docker build -t tg-parser .
docker run --env-file .env tg-parser
```

## Create a new Telegram session

```bash
python utils/_temp.py
```

Paste the exported `session_string` into the `sessions` sheet.

## Manual trigger

Actions → **Telegram Parser** → **Run workflow**.

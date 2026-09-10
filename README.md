# VibingIPO-Personal_Investing_Bot

> Investing in IPOs using vibes, GMP, and just enough retail data to call it research.

A deterministic, standard-library-only Python monitor scheduled for **3:00 PM Asia/Kolkata every weekday**. It checks:

- [IPO Watch live GMP](https://ipowatch.in/ipo-grey-market-premium-latest-ipo-gmp/) for IPOs whose status is exactly `Open` and GMP is strictly greater than 25%.
- [Chittorgarh live subscription report](https://www.chittorgarh.com/report/ipo-subscription-status-live-bidding-data-bse-nse/21/) for Retail Individual Investor subscription in times.

Each qualifying IPO is sent as a separate Telegram message containing only its name, GMP amount, GMP percentage, closing date, RII subscription, source names, and check time. If nothing qualifies, it sends nothing.

The monitor deliberately fails closed. Anti-bot/unavailable responses produce a Telegram diagnostic naming the source. Missing, renamed, added, reordered, duplicated, or structurally changed required columns produce a maintenance diagnostic. Missing, ambiguous, or date-inconsistent cross-source matches also produce a diagnostic, and no normal market alert is sent.

Company matching is exact after a small, fixed normalization of punctuation and legal suffixes such as `Ltd.` and `India`; it never uses fuzzy matching or guesses.

## Repository layout

- `ipo_monitor/`: fetch, parser, matching, formatting, and Telegram modules.
- `tests/fixtures/`: saved offline source fixtures with no credentials or personal data.
- `tests/`: deterministic parser, matching, formatting, and application tests.
- `scripts/windows/`: optional DPAPI-based local Telegram setup and send helpers.
- `.github/workflows/ipo-monitor.yml`: scheduled and manually dispatchable cloud job.

## Deploy on GitHub

1. Create a private GitHub repository and push this project to its `main` branch.
2. In **Settings → Secrets and variables → Actions → New repository secret**, add:
   - `TELEGRAM_BOT_TOKEN`: token issued by BotFather.
   - `TELEGRAM_CHAT_ID`: destination user, group, or channel ID.
3. In **Actions**, enable workflows if prompted.
4. Open **Actions → VibingIPO-Personal_Investing_Bot → Run workflow → Run workflow** for the first cloud test.

The workflow uses a free-tier-compatible `ubuntu-latest` runner and cron `30 9 * * 1-5` (09:30 UTC = 15:00 Asia/Kolkata, Monday-Friday). GitHub schedules can start late under load; alerts contain the actual check time.

## Test locally

Run the deterministic fixture suite locally (no network or Telegram access):

```powershell
python -m unittest discover -s tests -v
```

For an authorized real check, set temporary environment variables in the current shell and run:

```powershell
$env:TELEGRAM_BOT_TOKEN = "your-token"
$env:TELEGRAM_CHAT_ID = "your-chat-id"
python -m ipo_monitor
```

The manual GitHub workflow uses the same tests, live source checks, strict validation, and encrypted secrets as the schedule.

### Optional Windows local helper

For local development only, `scripts/windows/setup-telegram.ps1` prompts for a bot token without displaying it, finds the latest private bot chat, tests delivery, and writes `scripts/windows/telegram-config.json`. The token in that file is protected with Windows DPAPI for the current Windows user. The generated file still contains destination metadata, is intentionally ignored by Git, and must never be copied to GitHub.

Use `scripts/windows/send-telegram-alert.ps1 -Message "test"` to send through that local configuration. These helpers are separate from the cloud monitor: GitHub-hosted runners cannot decrypt a Windows DPAPI file and instead receive `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` through Actions encrypted repository secrets.

## Expected Telegram behavior

- **Qualifying IPO(s):** one message per IPO with the seven requested lines.
- **No qualifying IPO:** no Telegram message; the Actions log reports zero alerts.
- **Source unavailable/blocked:** one diagnostic naming IPO Watch or Chittorgarh; the job exits nonzero.
- **Schema/layout change:** one diagnostic naming the source and stating that manual maintenance is required; the job exits nonzero.
- **Unmatched/ambiguous subscription data:** one diagnostic; no partial normal alerts are sent; the job exits nonzero.

## Security

- Never commit a bot token, chat ID, `.env`, `telegram-config.json`, local encrypted credential file, logs, or generated output. The `.gitignore` excludes these common paths.
- Store production values only as GitHub Actions encrypted repository secrets.
- The Telegram client does not print its token or include the token-bearing request URL in errors.
- Keep the repository private unless you intentionally review it for public release. Rotate the bot token immediately if it is ever exposed.

## Troubleshooting

- **`Missing required environment variable(s)`**: create both Actions secret names exactly as shown above, then rerun the workflow.
- **Source unavailable/blocked**: inspect the named source manually. HTTP failures and anti-bot pages are never treated as market data.
- **Columns/layout changed**: update the explicit contracts and saved fixtures only after manually verifying the source; the parser intentionally does not self-heal.
- **Unmatched subscription row**: compare the IPO names and closing dates on both sites before changing normalization rules.
- **Telegram API error**: confirm the bot is allowed to message the destination and that the token/chat ID secrets are current.
- **Scheduled run absent or late**: confirm Actions is enabled on the default branch. GitHub cron timing is best-effort.
- **Duplicate Telegram alerts**: ensure no second scheduler or legacy automation is running the same monitor alongside this workflow.

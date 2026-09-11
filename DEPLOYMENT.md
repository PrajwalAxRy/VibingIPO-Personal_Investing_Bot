# Deployment and development guide

This guide covers the repository structure, self-hosting, testing, GitHub Actions deployment, local Windows helpers, security, and troubleshooting for VibingIPO-Personal_Investing_Bot.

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

The workflow uses a free-tier-compatible `ubuntu-latest` runner. Its weekday cron entries cover 09:00 through 10:00 UTC in 10-minute steps, corresponding to 2:30 through 3:30 PM Asia/Kolkata. There are no automatic attempts after 3:30 PM. GitHub schedules are best-effort and can start late under load.

### Retry and completion behavior

Each run derives the current date in Asia/Kolkata and checks the GitHub Actions artifact API before reading Telegram secrets or fetching either market source. An unexpired artifact named `vibingipo-daily-complete-YYYY-MM-DD` means that day's complete outcome was already delivered, so the run exits without fetching or sending.

When no marker exists, the run fetches and validates all data, then sends either every qualifying IPO alert or the explicit `No qualifying IPOs today.` outcome. A local marker file is written only after Telegram has confirmed every required send. The workflow uploads that file as the date-specific artifact only after the monitor step succeeds.

The workflow grants its built-in `GITHUB_TOKEN` only `contents: read` and `actions: read`. Artifact upload uses GitHub's workflow artifact service through `actions/upload-artifact`; no PAT or additional secret is needed. Markers request 90-day retention, which is comfortably longer than their one-day idempotency purpose. Repository or organization retention limits can shorten that period, and deleting the current day's artifact deliberately removes the same-day skip guard.

There is an unavoidable distributed-systems edge case between Telegram acceptance and durable artifact upload: if Telegram accepts the complete outcome but the runner is lost before the artifact upload finishes, a later attempt can send the outcome again. Similarly, if several IPO alerts are required and a later send fails, earlier successful messages may repeat on retry. The monitor never marks such a partial attempt complete because suppressing the retry could omit part of the daily outcome.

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

Local runs use `.vibingipo-completion/YYYY-MM-DD.json` instead of the GitHub artifact API. A second local run on the same India date skips fetching and sending. Do not delete the marker and rerun against a live Telegram destination unless another real daily outcome is intended.

The manual GitHub workflow uses the same tests, live source checks, strict validation, and encrypted secrets as the schedule.

### Optional Windows local helper

For local development only, `scripts/windows/setup-telegram.ps1` prompts for a bot token without displaying it, finds the latest private bot chat, tests delivery, and writes `scripts/windows/telegram-config.json`. The token in that file is protected with Windows DPAPI for the current Windows user. The generated file still contains destination metadata, is intentionally ignored by Git, and must never be copied to GitHub.

Use `scripts/windows/send-telegram-alert.ps1 -Message "test"` to send through that local configuration. These helpers are separate from the cloud monitor: GitHub-hosted runners cannot decrypt a Windows DPAPI file and instead receive `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` through Actions encrypted repository secrets.

## Expected Telegram behavior

- **Qualifying IPO(s):** one message per qualifying IPO closing that day with IPO name, GMP percentage, IPO closing date, RII subscription, and the `100 ÷ retail subscription` IPO allotment chance.
- **Normal alert exclusions:** GMP amount, source names, and check time are intentionally omitted.
- **No qualifying IPO:** one Telegram message stating `No qualifying IPOs today.`
- **Already completed today:** no source fetch and no Telegram call; the existing completion artifact remains unchanged.
- **Source unavailable/blocked:** one diagnostic naming IPO Watch or Chittorgarh; the job exits nonzero.
- **Schema/layout change:** one diagnostic naming the source and stating that manual maintenance is required; the job exits nonzero.
- **Unmatched/ambiguous subscription data:** one diagnostic; no partial normal alerts are sent; the job exits nonzero.
- **Telegram or artifact persistence failure:** no completion artifact is created; the next scheduled attempt retries.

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
- **Scheduled run absent or late**: confirm Actions is enabled on the default branch. GitHub cron timing is best-effort; the configured times are requested start times rather than timing guarantees.
- **Completion lookup fails**: confirm the workflow retains `actions: read` permission and exposes `${{ github.token }}` as `GITHUB_TOKEN` to the monitor step.
- **Duplicate Telegram alerts**: ensure no second scheduler or legacy automation is running the same monitor. Also inspect whether the current day's completion artifact was deleted or whether the runner failed after Telegram delivery but before artifact upload.

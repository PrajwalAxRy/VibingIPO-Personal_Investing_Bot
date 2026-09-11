# VibingIPO-Personal_Investing_Bot

> Investing in IPOs using vibes, GMP, and just enough retail data to call it research.

VibingIPO is a focused Telegram alert service for Indian IPO watchers. Every weekday afternoon, it checks whether any IPO closing that day combines strong grey-market sentiment with live retail demand. The first successful attempt delivers one complete daily outcome: qualifying alert(s), or an explicit message that no IPO qualified.

## Why it exists

IPO data is scattered across sites, changes during the day, and is easy to overread. VibingIPO brings two signals into one consistent message:

- **GMP percentage** from IPO Watch.
- **RII subscription** from Chittorgarh.

The goal is not to predict listings or make investment decisions for you. It is to remove repetitive checking and give you a clean starting point for your own research.

## How it works

1. GitHub Actions attempts the monitor every weekday at 2:30 PM, then every 10 minutes through 3:30 PM Asia/Kolkata.
2. Before fetching market data, the monitor checks for that India date's durable completion artifact and exits immediately if one exists.
3. The monitor fetches the live GMP tables from IPO Watch and the mainboard and SME subscription data behind Chittorgarh's report.
4. Both sources are checked against explicit schemas before any value is trusted.
5. The monitor keeps only IPO Watch rows whose status is `Open`, whose GMP is above 25%, and whose verified closing date is that day.
6. Each match is joined to one Chittorgarh row using deterministic company-name normalization, then its closing date is cross-checked.
7. Valid matches are formatted and sent through the Telegram Bot API. If there are no matches, the bot sends `No qualifying IPOs today.`
8. Only after every required Telegram call succeeds does the workflow upload the date-specific completion artifact. Later attempts that day skip all fetching and sending.

## What gets an alert

An IPO must satisfy all three rules:

1. Its IPO Watch status is exactly **Open**.
2. Its GMP percentage is **strictly above 25%**.
3. Its verified IPO closing date is **today in Asia/Kolkata**.

For every match, the Telegram alert contains only:

- IPO name
- GMP percentage
- IPO closing date
- RII subscription in times
- IPO allotment chance percentage, calculated as `100 ÷ retail subscription`

Normal alerts do not include the GMP amount, source names, or check time.

No qualifying IPO produces the explicit daily message `No qualifying IPOs today.`

## How to receive the alerts

### Use the owner-hosted feed

The current hosted instance posts to a private, owner-configured Telegram destination. If the owner gives you access to that chat or channel, there is nothing to install, no GitHub account is required, and you never need the bot token. Alerts arrive automatically on qualifying weekdays.

The bot is currently **not** an interactive public bot: sending `/start` does not self-register a new recipient, and it does not answer on-demand IPO queries. Public self-service access would require a shared Telegram channel or an additional subscriber/on-demand bot service.

### Run your own copy

If you want your own private destination and schedule:

1. Fork or clone this repository.
2. Create a Telegram bot with BotFather and start a chat with it.
3. Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` as GitHub Actions repository secrets.
4. Open **Actions → VibingIPO-Personal_Investing_Bot → Run workflow**.
5. Confirm the run succeeds and the test alert behavior matches your expectation.

The included schedule then retries automatically from 2:30 PM through 3:30 PM Asia/Kolkata, Monday through Friday, stopping as soon as that day's outcome is complete.

For complete setup commands, local Windows helpers, security guidance, testing, and troubleshooting, see [DEPLOYMENT.md](DEPLOYMENT.md).

## Designed to fail safely

Market alerts are never assembled from partial or guessed data. The monitor sends a diagnostic instead of a normal alert when:

- either source is unavailable or blocked;
- a required source column or layout changes;
- a qualifying IPO cannot be matched uniquely across both sources; or
- the two sources disagree on its closing date.

The parsers use explicit schemas and deterministic tests with saved fixtures. They do not silently infer renamed columns or fuzzy-match uncertain data.

Diagnostics never create a completion marker. Source, parsing, matching, Telegram, and marker-upload failures therefore remain eligible for the next scheduled attempt. Completion markers are GitHub Actions artifacts retained for 90 days and read with the workflow's least-privilege `GITHUB_TOKEN`; no personal access token is required.

## Data sources and timing

- [IPO Watch live GMP](https://ipowatch.in/ipo-grey-market-premium-latest-ipo-gmp/)
- [Chittorgarh live subscription report](https://www.chittorgarh.com/report/ipo-subscription-status-live-bidding-data-bse-nse/21/)
- Schedule: weekdays at **2:30, 2:40, 2:50, 3:00, 3:10, 3:20, and 3:30 PM Asia/Kolkata**

GMP is unofficial, unregulated, and can change quickly. This project is an information monitor, not investment advice or an automated trading system.

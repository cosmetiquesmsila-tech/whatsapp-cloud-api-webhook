# WhatsApp bot on the Cloud API that costs nothing while idle

A WhatsApp bot in Python with FastAPI on Meta's **WhatsApp Cloud API**. Meta
sends each incoming message to the bot's webhook as an HTTPS `POST`, and the
bot replies through the Graph API, so nothing has to run between messages:
the bot can scale to zero, and the next message wakes it.

- **Answers Meta's verification request** when you save the callback URL in
  the App Dashboard.
- **Checks `X-Hub-Signature-256`** over the raw body with your app secret,
  and answers anything else with `401`.
- **Answers Meta first, then replies.** The reply runs after the `200`, so a
  slow Graph API call never makes Meta retry.
- **Replies to users with a username**, who can arrive without a phone
  number, by their business-scoped user ID.
- **Logs Meta's reason in one line** when it refuses a reply, such as an
  expired token.
- **`pytest`** signs requests the way Meta does and captures the Graph API
  call, so the tests need no WhatsApp number.

It runs anywhere that runs Python and FastAPI. On
[Gregale](https://gregale.dev) it pauses about a second after each message
and isn't billed while paused or parked, so a bot that is barely used fits
the Free plan.

## The Cloud API, not a WhatsApp Web library

Most "WhatsApp bot hosting" scripts run on an unofficial library that logs
in as WhatsApp Web, such as whatsapp-web.js or Baileys. Those keep a
connection open all the time, sign in with a QR code and session files, and
aren't affiliated with WhatsApp, so the number can be blocked. The Cloud API
is Meta's own: messages arrive by webhook, and the bot runs only while it
handles one.

## Run it locally

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
```

To start the server, set the three variables below and run
`uvicorn main:app --port 8000`. Meta can't reach `localhost`, so test with
`pytest`, or deploy and use the public URL.

## Configuration

| Variable | What it is |
|---|---|
| `WHATSAPP_VERIFY_TOKEN` | A value you choose, such as `openssl rand -hex 32`. Enter the same value in the App Dashboard. |
| `WHATSAPP_APP_SECRET` | Your Meta app's secret, from **App settings → Basic**. Meta signs every notification with it. |
| `WHATSAPP_ACCESS_TOKEN` | A system user's access token, from **Business Settings → System users**. The temporary token on the API Setup page expires quickly. |
| `WHATSAPP_GRAPH_URL` | Optional. Defaults to `https://graph.facebook.com/v23.0`, the version in Meta's get-started sample; use your app's version. |

The app exits at startup if any of the first three is missing.

## Deploy to Gregale

```sh
cat > ../whatsapp.secrets <<EOF
WHATSAPP_VERIFY_TOKEN=$(openssl rand -hex 32)
WHATSAPP_APP_SECRET=<app secret>
WHATSAPP_ACCESS_TOKEN=<system user token>
EOF
gregale deploy --name my-whatsapp-bot --secrets-file ../whatsapp.secrets
```

Gregale finds FastAPI in `requirements.txt` and starts the app with
Uvicorn; no Dockerfile needed. `access: public` in `gregale.yaml` matters:
Meta can't send a Gregale API key, and without it an app on Hobby and above
asks every caller for one before the request reaches your code. Keep the
secrets file out of the repository.

## Connect Meta

In the App Dashboard, open **WhatsApp → Configuration** (**Use cases →
Customize → Configuration** for an app made with the WhatsApp use case):

1. Set the callback URL to
   `https://my-whatsapp-bot.gregale.app/whatsapp/webhook`.
2. Set the verify token to `WHATSAPP_VERIFY_TOKEN` from your secrets file,
   and save. Meta calls the URL once to check it.
3. Subscribe to the `messages` field.

Send your business number a message; the bot answers `You said: …`.

## Retries and duplicates

If the webhook doesn't answer `200`, Meta retries with decreasing frequency
for up to 7 days, and a retry can deliver a message twice. The bot as
written would answer twice. To prevent that, store the `id` of each message
you handle, for example in Postgres, and skip ones you've seen.
[fastapi-postgres-jobs](https://github.com/gregale-dev/fastapi-postgres-jobs)
shows FastAPI with Postgres on Gregale.

## What it costs

- **Hosting on Gregale.** The Free plan runs 1 app with 256 MB and 20
  GB-RAM-hours a month. The bot runs only while it handles a message.
- **Messages on Meta**, since October 1, 2026: messages users send you are
  free. Replies within the 24-hour window that each user message opens are
  free for the first 1,000 a month per business phone number, then charged
  per message by the user's country. Without a payment method on file, Meta
  stops delivering them after the 1,000. Messages outside that window must
  be templates, charged at Meta's rates. See
  [Meta's pricing](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing).

## What we tested

We deployed this repository on Gregale on 2026-12-03 at 256 MB, the Free
plan's size, and sent it the requests Meta sends, signed with a test app
secret:

- **Verification:** the right verify token got the challenge back; a wrong
  one got `403`.
- **Signatures:** an unsigned request and one with a bad signature got
  `401`.
- **Messages:** a status update got `200` and no reply. A text message from
  a phone number, and one from a username without a number, got `200`, and
  then the Graph API call went out. With a placeholder access token, Meta
  answered `401` "Invalid OAuth access token", which the bot logged in one
  line.
- **Waking after 13 minutes idle:** the first byte of the `200` left 28 ms
  after the wake began, and the Graph API call followed.
- **Starting from a snapshot**, as on the first request after a deploy: the
  app was restored in 54 ms and sent its first byte at 101 ms.

We didn't connect a live WhatsApp number. The walkthrough, with what Meta
charges and how a WhatsApp Web library compares, is
[How to host a WhatsApp bot on the Cloud API](https://gregale.dev/articles/host-whatsapp-bot-cloud-api-webhook).

## Other examples

- [telegram-bot-webhook](https://github.com/gregale-dev/telegram-bot-webhook):
  a Telegram bot on webhooks with FastAPI.
- [discord-bot-interactions](https://github.com/gregale-dev/discord-bot-interactions):
  a Discord slash-command bot on an Interactions Endpoint URL.
- [slack-bolt-http](https://github.com/gregale-dev/slack-bolt-http): a Slack
  app built with Bolt in HTTP mode.

## Using a coding agent

`AGENTS.md` tells Codex, Cursor, Claude Code and other agents how to deploy
and check this bot with the `gregale` CLI. See also
[Deploy FastAPI](https://gregale.dev/docs/deploy-fastapi) and
[Use Gregale from coding agents](https://gregale.dev/docs/agents).

## License

MIT

"""A WhatsApp bot on Meta's Cloud API. Meta sends each incoming message to
this webhook, and the bot replies through the Graph API, so nothing has to run
between messages."""

import hashlib
import hmac
import json
import logging
import os
import urllib.error
import urllib.request

from fastapi import BackgroundTasks, FastAPI, Request, Response

REQUIRED = ("WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_ACCESS_TOKEN")
missing = [name for name in REQUIRED if not os.environ.get(name)]
if missing:
    raise SystemExit(
        f"Set {', '.join(missing)}. The README says where each value comes from."
    )

VERIFY_TOKEN = os.environ["WHATSAPP_VERIFY_TOKEN"]
APP_SECRET = os.environ["WHATSAPP_APP_SECRET"].encode()
ACCESS_TOKEN = os.environ["WHATSAPP_ACCESS_TOKEN"]
# v23.0 is the version in Meta's get-started sample. Use your app's version.
GRAPH_URL = os.environ.get("WHATSAPP_GRAPH_URL", "https://graph.facebook.com/v23.0")

app = FastAPI()
log = logging.getLogger("uvicorn.error")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/whatsapp/webhook")
def verify(request: Request):
    # Meta calls this once, when you save the callback URL.
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and hmac.compare_digest(
        q.get("hub.verify_token", ""), VERIFY_TOKEN
    ):
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    return Response(status_code=403)


@app.post("/whatsapp/webhook")
async def receive(request: Request, background: BackgroundTasks):
    # Check the signature over the raw body: re-encoding parsed JSON would
    # not reproduce Meta's bytes.
    body = await request.body()
    expected = "sha256=" + hmac.new(APP_SECRET, body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(request.headers.get("x-hub-signature-256", ""), expected):
        return Response(status_code=401)

    for entry in json.loads(body).get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            # Status updates (sent, delivered, read) have no "messages".
            for message in value.get("messages", []):
                if message.get("type") == "text":
                    phone_number_id = value["metadata"]["phone_number_id"]
                    background.add_task(reply, phone_number_id, message)
    # Answer Meta first; the reply goes out after the response, so a slow
    # Graph API call never makes Meta retry.
    return Response(status_code=200)


def reply(phone_number_id: str, message: dict) -> None:
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "type": "text",
        "text": {"body": f"You said: {message['text']['body']}"},
    }
    # A user with a username may arrive without a phone number.
    if "from" in message:
        payload["to"] = message["from"]
    else:
        payload["recipient"] = message["from_user_id"]
    request = urllib.request.Request(
        f"{GRAPH_URL}/{phone_number_id}/messages",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {ACCESS_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    try:
        urllib.request.urlopen(request, timeout=10).read()
    except urllib.error.HTTPError as err:
        # Meta says why it refused a reply in the body: an expired token, a
        # user outside the 24-hour window, a missing payment method, ...
        detail = err.read().decode(errors="replace")[:500]
        log.error("Graph API answered %s: %s", err.code, detail)

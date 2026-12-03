"""Sends the webhook the requests Meta would, signed the way Meta signs them.
Needs no WhatsApp number or Meta account: the Graph API call is captured."""

import hashlib
import hmac
import io
import json
import os

os.environ.setdefault("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
os.environ.setdefault("WHATSAPP_APP_SECRET", "test-app-secret")
os.environ.setdefault("WHATSAPP_ACCESS_TOKEN", "test-access-token")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

client = TestClient(main.app)
PHONE_NUMBER_ID = "123456789012345"


@pytest.fixture
def sent(monkeypatch):
    """Captures each Graph API request instead of sending it."""
    calls = []

    class Answer:
        def read(self):
            return b'{"messages":[{"id":"wamid.test"}]}'

    def urlopen(request, timeout):
        calls.append(
            {
                "url": request.full_url,
                "auth": request.get_header("Authorization"),
                "json": json.loads(request.data),
            }
        )
        return Answer()

    monkeypatch.setattr(main.urllib.request, "urlopen", urlopen)
    return calls


def notification(messages=None, statuses=None):
    value = {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15550001234", "phone_number_id": PHONE_NUMBER_ID},
    }
    if messages is not None:
        value["messages"] = messages
    if statuses is not None:
        value["statuses"] = statuses
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "0", "changes": [{"field": "messages", "value": value}]}],
    }


def text(body, **sender):
    return {"id": "wamid.in", "timestamp": "0", "type": "text", "text": {"body": body}, **sender}


def post(payload, secret=os.environ["WHATSAPP_APP_SECRET"]):
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/whatsapp/webhook",
        content=body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": signature},
    )


def test_answers_meta_verification_with_the_challenge():
    res = client.get(
        "/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": os.environ["WHATSAPP_VERIFY_TOKEN"],
            "hub.challenge": "1158201444",
        },
    )
    assert res.status_code == 200
    assert res.text == "1158201444"


def test_refuses_verification_with_the_wrong_token():
    res = client.get(
        "/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"},
    )
    assert res.status_code == 403


def test_replies_to_a_text_message_by_phone_number(sent):
    res = post(notification(messages=[text("hello", **{"from": "4915112345678"})]))
    assert res.status_code == 200
    assert sent == [
        {
            "url": f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages",
            "auth": "Bearer test-access-token",
            "json": {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "type": "text",
                "text": {"body": "You said: hello"},
                "to": "4915112345678",
            },
        }
    ]


def test_replies_to_a_username_without_a_phone_number(sent):
    res = post(notification(messages=[text("hi", from_user_id="US.13491208655302741918")]))
    assert res.status_code == 200
    assert sent[0]["json"]["recipient"] == "US.13491208655302741918"
    assert "to" not in sent[0]["json"]


def test_rejects_a_bad_signature(sent):
    res = post(notification(messages=[text("hello", **{"from": "1"})]), secret="wrong")
    assert res.status_code == 401
    assert sent == []


def test_rejects_an_unsigned_request(sent):
    res = client.post("/whatsapp/webhook", json=notification(messages=[]))
    assert res.status_code == 401
    assert sent == []


def test_acknowledges_status_updates_without_replying(sent):
    res = post(notification(statuses=[{"id": "wamid.out", "status": "delivered"}]))
    assert res.status_code == 200
    assert sent == []


def test_ignores_messages_that_are_not_text(sent):
    image = {"id": "wamid.img", "from": "1", "type": "image", "image": {"id": "media"}}
    res = post(notification(messages=[image]))
    assert res.status_code == 200
    assert sent == []


def test_health_check():
    assert client.get("/healthz").json() == {"ok": True}


def test_logs_why_meta_refused_a_reply(monkeypatch, caplog):
    def urlopen(request, timeout):
        raise main.urllib.error.HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"error":{"message":"Invalid OAuth access token.","code":190}}'),
        )

    monkeypatch.setattr(main.urllib.request, "urlopen", urlopen)
    res = post(notification(messages=[text("hello", **{"from": "1"})]))
    assert res.status_code == 200
    assert "Graph API answered 401" in caplog.text
    assert "Invalid OAuth access token" in caplog.text

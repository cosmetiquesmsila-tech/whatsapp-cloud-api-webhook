import hashlib
import hmac
import json
import os
import urllib.request
from fastapi import BackgroundTasks, FastAPI, Request, Response

app = FastAPI()
VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "").encode()
ACCESS_TOKEN = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
ALLOWED_NUMBER = os.environ.get("ALLOWED_NUMBER", "")
HF_TOKEN = os.environ.get("HF_TOKEN", "")

def send_whatsapp(to, text):
    url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
    data = json.dumps({"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}}).encode()
    req = urllib.request.Request(url, data=data, headers={"Authorization": f"Bearer {ACCESS_TOKEN}", "Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=15).read()
    except Exception as e:
        print("send error", e)

def send_image(to, image_bytes, caption):
    url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/media"
    boundary = "----xxx"
    body = b"--" + boundary.encode() + b'\r\nContent-Disposition: form-data; name="file"; filename="img.jpg"\r\nContent-Type: image/jpeg\r\n\r\n' + image_bytes + b"\r\n--" + boundary.encode() + b'--\r\n'
    req = urllib.request.Request(url, data=body, headers={"Authorization": f"Bearer {ACCESS_TOKEN}", "Content-Type": f"multipart/form-data; boundary={boundary}", "messaging_product": "whatsapp"}, method="POST")
    try:
        resp = json.loads(urllib.request.urlopen(req, timeout=30).read())
        mid = resp.get("id")
        url2 = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
        data2 = json.dumps({"messaging_product": "whatsapp", "to": to, "type": "image", "image": {"id": mid, "caption": caption}}).encode()
        req2 = urllib.request.Request(url2, data=data2, headers={"Authorization": f"Bearer {ACCESS_TOKEN}", "Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req2, timeout=15).read()
    except Exception as e:
        print("image send error", e)
        send_whatsapp(to, "ما قدرتش نبعث الصورة، عاودي حاولي 12")

def hf_image(prompt):
    url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
    req = urllib.request.Request(url, data=prompt.encode(), headers={"Authorization": f"Bearer {HF_TOKEN}", "Content-Type": "application/json"}, method="POST")
    return urllib.request.urlopen(req, timeout=60).read()

def hf_chat(prompt):
    url = "https://router.huggingface.co/hf-inference/models/meta-llama/Meta-Llama-3.1-8B-Instruct"
    payload = json.dumps({"messages": [{"role": "user", "content": prompt}], "max_tokens": 300}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Authorization": f"Bearer {HF_TOKEN}", "Content-Type": "application/json"}, method="POST")
    try:
        resp = json.loads(urllib.request.urlopen(req, timeout=30).read())
        return resp["choices"][0]["message"]["content"]
    except Exception as e:
        print("chat error", e)
        return "راني هنا حبي 12 ❤️ واش تحبي نديرلك؟"

def handle(payload):
    try:
        entry = payload["entry"][0]["changes"][0]["value"]
        if "messages" not in entry:
            return
        msg = entry["messages"][0]
        sender = msg.get("from", "")
        if ALLOWED_NUMBER and sender not in ALLOWED_NUMBER and sender != ALLOWED_NUMBER.replace("+", "") and sender != ALLOWED_NUMBER.replace("213", "0", 1):
            print("blocked", sender)
            return
        text = msg.get("text", {}).get("body", "")
        if not text:
            return
        low = text.lower()
        if low.startswith("/image") or "صورة" in text or "صوره" in text or "image" in low or "تخيل" in text or "ارسم" in text:
            prompt = text.replace("/image", "").replace("صورة", "").replace("image", "").strip() or text
            send_whatsapp(sender, "راكي نستنى نولدلك الصورة 12... 🎨")
            img = hf_image(prompt)
            send_image(sender, img, "هاهي صورتك 12 ❤️")
        else:
            reply = hf_chat(text)
            send_whatsapp(sender, reply)
    except Exception as e:
        print("handle error", e)

@app.get("/webhook")
async def verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == VERIFY_TOKEN:
        return Response(content=q.get("hub.challenge", ""), media_type="text/plain")
    return Response(status_code=403)

@app.post("/webhook")
async def webhook(request: Request, background_tasks: BackgroundTasks):
    raw = await request.body()
    sig = request.headers.get("X-Hub-Signature-256", "")
    expected = "sha256=" + hmac.new(APP_SECRET, raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return Response(status_code=403)
    payload = json.loads(raw)
    background_tasks.add_task(handle, payload)
    return Response(status_code=200)

@app.get("/")
async def root():
    return {"status": "ok 12"}

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Dict, Optional
import uvicorn
import os
import time
import wave
import contextlib
import requests
import random
from datetime import datetime
import base64
import io

app = FastAPI(title="AgriLive Agent MVP", version="0.1.0")
IS_VERCEL = bool(os.getenv("VERCEL"))
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
AUDIO_DIR = os.path.join(STATIC_DIR, "audio")
if not IS_VERCEL:
    os.makedirs(AUDIO_DIR, exist_ok=True)
    try:
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    except Exception:
        pass

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# --- In-memory docs (MVP) ---
DOCS = [
    {"id": "CERT-2024-001", "title": "批次A检测报告", "text": "机构X检测，农残合格，编号NO.7788", "sku": "SKU-APPLE-A"},
    {"id": "LOG-7788", "title": "批次A物流", "text": "冷链运输，10月12日到仓", "sku": "SKU-APPLE-A"},
    {"id": "ORIGIN-A", "title": "产地信息", "text": "山东栖霞张三果园，10月采收", "sku": "SKU-APPLE-A"},
    {"id": "CERT-2024-010", "title": "批次B检测报告", "text": "机构Y检测，重金属合格，编号NO.8899", "sku": "SKU-PEAR-B"},
]

# --- Caption state ---
CURRENT_CAPTION: Optional[str] = None


class GenerateReq(BaseModel):
    query: str
    sku: Optional[str] = None
    k: int = 3


class CaptionReq(BaseModel):
    text: str

class BroadcastReq(BaseModel):
    query: str
    sku: Optional[str] = None
    k: int = 3
    caption_max_len: int = 60
    speak: bool = False
    voice: Optional[str] = None

class TTSReq(BaseModel):
    text: str
    voice: Optional[str] = None

class SpeakReq(BaseModel):
    text: Optional[str] = None
    audio_url: Optional[str] = None
    voice: Optional[str] = None

class ChatReq(BaseModel):
    message: str

def keyword_score(q: str, doc_text: str) -> int:
    q_tokens = [t for t in q.replace("，", " ").replace("。", " ").split() if t]
    score = 0
    for t in q_tokens:
        if t in doc_text:
            score += 1
    return score


def search_docs(q: str, k: int = 3, sku: Optional[str] = None) -> List[Dict]:
    candidates = [d for d in DOCS if (sku is None or d["sku"] == sku)]
    scored = sorted(candidates, key=lambda d: keyword_score(q, d["text"]), reverse=True)
    return scored[:k] if scored else candidates[:k]


def render_script(q: str, hits: List[Dict]) -> str:
    evidence = "；".join([f'{h["id"]}:{h["title"]}' for h in hits])
    return f'关于“{q}”，依据：{evidence}。该批次检测合格、冷链运输到仓，详细证据可在溯源页查看。'

def synth_silence_wav(path: str, seconds: float = 1.0, rate: int = 16000):
    frames = int(seconds * rate)
    with contextlib.closing(wave.open(path, "wb")) as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * frames)

def synth_silence_wav_bytes(seconds: float = 1.0, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    frames = int(seconds * rate)
    with contextlib.closing(wave.open(buf, "wb")) as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()

LAST_PLAYED_AUDIO_URL: Optional[str] = None

@app.get("/")
def root():
    if IS_VERCEL:
        return RedirectResponse(url="/chat")
    return {"ok": True, "service": "AgriLive Agent MVP"}

@app.get("/api/index")
def api_index():
    return {"ok": True, "service": "AgriLive Agent MVP", "vercel": IS_VERCEL}


@app.post("/generate")
def generate(req: GenerateReq):
    hits = search_docs(req.query, req.k, req.sku)
    script = render_script(req.query, hits)
    return {"script": script, "evidence": hits}


@app.post("/caption")
def set_caption(req: CaptionReq):
    global CURRENT_CAPTION
    CURRENT_CAPTION = req.text
    return {"ok": True, "caption": CURRENT_CAPTION}


@app.get("/caption")
def get_caption():
    return {"caption": CURRENT_CAPTION}

@app.post("/tts/synthesize")
def tts_synthesize(req: TTSReq):
    vendor_url = os.getenv("TTS_VENDOR_URL")
    vendor_token = os.getenv("TTS_VENDOR_TOKEN")
    if vendor_url:
        try:
            headers = {"Authorization": f"Bearer {vendor_token}"} if vendor_token else {}
            payload = {"text": req.text}
            if req.voice:
                payload["voice"] = req.voice
            r = requests.post(vendor_url, json=payload, headers=headers, timeout=15)
            r.raise_for_status()
            data = r.json()
            audio_url = data.get("audio_url") or data.get("url")
            if audio_url:
                return {"ok": True, "audio_url": audio_url, "voice": req.voice}
        except Exception:
            pass
    if os.getenv("VERCEL"):
        wav_bytes = synth_silence_wav_bytes(seconds=1.0)
        b64 = base64.b64encode(wav_bytes).decode("ascii")
        data_url = f"data:audio/wav;base64,{b64}"
        return {"ok": True, "audio_url": data_url, "voice": req.voice}
    else:
        ts = int(time.time() * 1000)
        fname = f"tts-{ts}.wav"
        fpath = os.path.join(AUDIO_DIR, fname)
        synth_silence_wav(fpath, seconds=1.0)
        url = f"/static/audio/{fname}"
        return {"ok": True, "audio_url": url, "voice": req.voice}

@app.post("/digital-human/speak")
def digital_human_speak(req: SpeakReq):
    global LAST_PLAYED_AUDIO_URL
    vendor_url = os.getenv("DIGITAL_HUMAN_URL")
    vendor_token = os.getenv("DIGITAL_HUMAN_TOKEN")
    audio_url = req.audio_url
    if vendor_url:
        try:
            headers = {"Authorization": f"Bearer {vendor_token}"} if vendor_token else {}
            payload = {}
            if req.text:
                payload["text"] = req.text
                if req.voice:
                    payload["voice"] = req.voice
            if audio_url:
                payload["audio_url"] = audio_url
            r = requests.post(vendor_url, json=payload, headers=headers, timeout=15)
            r.raise_for_status()
            data = r.json()
            playback_url = data.get("playback_url") or audio_url
            LAST_PLAYED_AUDIO_URL = playback_url
            return {"ok": True, "playback_url": playback_url}
        except Exception:
            pass
    if not audio_url and req.text:
        ts = int(time.time() * 1000)
        fname = f"tts-{ts}.wav"
        fpath = os.path.join(AUDIO_DIR, fname)
        synth_silence_wav(fpath, seconds=1.0)
        audio_url = f"/static/audio/{fname}"
    LAST_PLAYED_AUDIO_URL = audio_url
    return {"ok": True, "playback_url": audio_url}

@app.post("/broadcast")
def broadcast(req: BroadcastReq):
    hits = search_docs(req.query, req.k, req.sku)
    script = render_script(req.query, hits)
    cap = script
    if len(cap) > req.caption_max_len:
        cap = cap[: req.caption_max_len - 1] + "…"
    global CURRENT_CAPTION
    CURRENT_CAPTION = cap
    audio_url = None
    playback = None
    if req.speak:
        tts_payload = TTSReq(text=script, voice=req.voice)
        tts_res = tts_synthesize(tts_payload)
        audio_url = tts_res.get("audio_url")
        speak_payload = SpeakReq(audio_url=audio_url, voice=req.voice)
        dh_res = digital_human_speak(speak_payload)
        playback = dh_res.get("playback_url")
    return {"script": script, "caption": CURRENT_CAPTION, "evidence": hits, "audio_url": audio_url, "playback_url": playback}


@app.get("/caption/ui", response_class=HTMLResponse)
def caption_ui():
    return """
    <!doctype html>
    <html lang="zh-CN">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>字幕层</title>
      <style>
        html, body { margin: 0; padding: 0; background: transparent; }
        .wrap {
          width: 100vw; height: 100vh;
          display: flex; align-items: flex-end; justify-content: center;
          background: transparent;
        }
        .caption {
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
          font-size: 48px; line-height: 1.3; font-weight: 700;
          color: #ffffff;
          text-align: center;
          padding: 16px 24px;
          background: rgba(0,0,0,0.35);
          border-radius: 12px;
          box-shadow: 0 6px 24px rgba(0,0,0,0.3);
          text-shadow: 0 2px 0 rgba(0,0,0,0.15);
          max-width: 90vw;
          margin: 24px;
        }
      </style>
    </head>
    <body>
      <div class="wrap">
        <div id="caption" class="caption">字幕加载中…</div>
      </div>
      <script>
        async function fetchCaption() {
          try {
            const res = await fetch('/caption', { cache: 'no-store' });
            const data = await res.json();
            document.getElementById('caption').textContent = data.caption || '';
          } catch (e) {}
        }
        fetchCaption();
        setInterval(fetchCaption, 1000);
      </script>
    </body>
    </html>
    """

def generate_chat_reply(msg: str) -> str:
    m = msg.strip().lower()
    now = datetime.now().strftime("%H:%M")
    jokes = [
        "为什么程序员喜欢冬天？因为没有虫子。",
        "我正在练习拖延症，明天再告诉你结果。",
        "鱼为什么不说话？因为水话太多。",
        "今天的目标：开心一点，吃好一点，躺平多一点。"
    ]
    suggestions = [
        "要不要玩个词语接龙？你先来。",
        "给你一个小挑战：用三句话夸夸自己。",
        "我们来脑洞题：如果猫会说话，它第一句会说什么？",
        "试试 5 分钟呼吸放松，深吸气，慢慢呼气。"
    ]
    if "你好" in msg or "嗨" in msg or "hi" in m:
        return "你好呀！今天过得怎么样？要不要聊聊有趣的事？"
    if "无聊" in msg or "boring" in m:
        return random.choice(suggestions)
    if "笑话" in msg:
        return random.choice(jokes)
    if "时间" in msg or "几点" in msg:
        return f"现在是 {now}，一起找点有意思的事做吧。"
    if "天气" in msg:
        return "我不连天气服务，但可以一起想想雨天做什么。"
    if "累" in msg or "压力" in msg:
        return "辛苦了，给自己一点喘息的空间，我在这儿陪你聊。"
    return "我懂你～继续说说吧，或者让我讲个笑话、出个小游戏？"

@app.post("/chat/respond")
def chat_respond(req: ChatReq):
    reply = generate_chat_reply(req.message)
    return {"reply": reply}

@app.get("/chat", response_class=HTMLResponse)
def chat_ui():
    return """
    <!doctype html>
    <html lang="zh-CN">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>陪你聊聊天</title>
      <style>
        :root { color-scheme: light dark; }
        html, body { margin: 0; padding: 0; height: 100%; }
        body {
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
          background: #0f172a; color: #e5e7eb;
          display: flex; align-items: center; justify-content: center;
        }
        .card {
          width: 100%; max-width: 760px;
          background: #111827; border-radius: 16px;
          box-shadow: 0 12px 30px rgba(0,0,0,0.4);
          border: 1px solid rgba(255,255,255,0.06);
          overflow: hidden;
        }
        .header {
          padding: 16px 20px; border-bottom: 1px solid rgba(255,255,255,0.06);
          display: flex; align-items: center; gap: 12px;
        }
        .dot { width: 8px; height: 8px; border-radius: 50%; background: #34d399; box-shadow: 0 0 12px #34d399; }
        .title { font-size: 18px; font-weight: 700; }
        .chat {
          height: 56vh; padding: 16px; overflow-y: auto;
          display: flex; flex-direction: column; gap: 10px;
          background: linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));
        }
        .msg { max-width: 75%; padding: 10px 14px; border-radius: 12px; }
        .user { align-self: flex-end; background: #2563eb; color: #fff; border-bottom-right-radius: 4px; }
        .bot { align-self: flex-start; background: #1f2937; color: #e5e7eb; border-bottom-left-radius: 4px; }
        .input {
          display: flex; gap: 10px; padding: 14px; border-top: 1px solid rgba(255,255,255,0.06); background: #0b1220;
        }
        input[type="text"] {
          flex: 1; padding: 12px 14px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.08);
          background: #0a0f1a; color: #e5e7eb; outline: none;
        }
        button {
          padding: 10px 16px; border-radius: 10px; border: none; font-weight: 600;
          background: #2563eb; color: #fff; cursor: pointer;
        }
        .tools { display: flex; align-items: center; gap: 12px; padding: 0 14px 14px; color: #9ca3af; }
        label { display: flex; align-items: center; gap: 6px; cursor: pointer; }
        audio { display: none; }
      </style>
    </head>
    <body>
      <div class="card">
        <div class="header">
          <div class="dot"></div>
          <div class="title">无聊聊聊站</div>
        </div>
        <div id="chat" class="chat"></div>
        <div class="input">
          <input id="text" type="text" placeholder="说点什么吧…" />
          <button id="send">发送</button>
        </div>
        <div class="tools">
          <label><input id="speak" type="checkbox" /> 朗读回复</label>
          <span id="hint">支持：笑话、时间、无聊、天气等关键词</span>
        </div>
        <audio id="player"></audio>
      </div>
      <script>
        const chat = document.getElementById('chat');
        const input = document.getElementById('text');
        const send = document.getElementById('send');
        const speak = document.getElementById('speak');
        const player = document.getElementById('player');

        function addMsg(text, who) {
          const div = document.createElement('div');
          div.className = 'msg ' + (who === 'user' ? 'user' : 'bot');
          div.textContent = text;
          chat.appendChild(div);
          chat.scrollTop = chat.scrollHeight;
        }

        async function say(text) {
          try {
            const res = await fetch('/tts/synthesize', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ text })
            });
            const data = await res.json();
            if (data && data.audio_url) {
              player.src = data.audio_url;
              player.play().catch(()=>{});
            }
          } catch (e) {}
        }

        async function sendMsg() {
          const t = input.value.trim();
          if (!t) return;
          addMsg(t, 'user');
          input.value = '';
          try {
            const res = await fetch('/chat/respond', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ message: t })
            });
            const data = await res.json();
            const reply = data.reply || '我在呢～';
            addMsg(reply, 'bot');
            if (speak.checked) {
              say(reply);
            }
          } catch (e) {
            addMsg('网络有点问题，稍后再试。', 'bot');
          }
        }

        send.addEventListener('click', sendMsg);
        input.addEventListener('keydown', (e) => {
          if (e.key === 'Enter') sendMsg();
        });
        addMsg('你好呀，我在这儿陪你聊天。', 'bot');
      </script>
    </body>
    </html>
    """

if __name__ == "__main__":
    uvicorn.run("server.app:app", host="0.0.0.0", port=8000, reload=True)

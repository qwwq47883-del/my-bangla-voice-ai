import asyncio
import io
import os
import re
import tempfile
import requests

from flask import Flask, request, send_file, render_template_string
import edge_tts

app = Flask(__name__)

HTML_PAGE = """
<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>My Bangla Voice AI</title>
<style>
body { font-family: sans-serif; max-width: 500px; margin: 20px auto; padding: 15px; background: #f4f4f9; }
.card { background: white; padding: 15px; border-radius: 10px; margin-bottom: 20px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
textarea, select, input, button { width: 100%; margin: 8px 0; padding: 12px; border-radius: 8px; border: 1px solid #ccc; box-sizing: border-box; font-size: 16px; }
input[type=range] { padding: 0; }
button { background: #16a34a; color: white; font-weight: bold; border: none; cursor: pointer; }
.clone-btn { background: #2563eb; }
small { color: #666; }
</style>
</head>
<body>

<h2>🎙️ My Bangla Voice AI</h2>

<div class="card">
<h3>১. সাধারণ বাংলা ভয়েস</h3>
<form method="POST" action="/generate">
<textarea name="text" rows="4" placeholder="এখানে বাংলা সংলাপ লিখুন..." required></textarea>

<select name="voice">
<option value="bn-BD-PradeepNeural">পুরুষ কণ্ঠ (বাংলাদেশ)</option>
<option value="bn-BD-NabanitaNeural">নারী কণ্ঠ (বাংলাদেশ)</option>
<option value="bn-IN-BashkarNeural">পুরুষ কণ্ঠ (ভারত)</option>
<option value="bn-IN-TanishaaNeural">নারী কণ্ঠ (ভারত)</option>
</select>

<label>কথার গতি:</label>
<select name="rate">
<option value="-20%">অনেক ধীর</option>
<option value="-10%" selected>ধীর ও স্পষ্ট</option>
<option value="+0%">স্বাভাবিক</option>
</select>

<label>পিচ:</label>
<select name="pitch">
<option value="-5Hz">একটু ভারী</option>
<option value="+0Hz" selected>স্বাভাবিক</option>
<option value="+5Hz">একটু চিকন</option>
</select>

<button type="submit">ভয়েস তৈরি করুন</button>
</form>
</div>

<div class="card">
<h3>২. নিজের কণ্ঠে ভয়েস তৈরি করুন</h3>
<p>তোমার Fish Audio-তে সংরক্ষিত কণ্ঠ ব্যবহার হবে।</p>

<form method="POST" action="/clone">
<textarea name="text" rows="6" placeholder="এখানে গল্প বা সংলাপ লিখুন..." required></textarea>

<label>কথার গতি: <span id="sv">0.90</span></label>
<input type="range" name="speed" min="0.7" max="1.1" step="0.05" value="0.9"
 oninput="document.getElementById('sv').textContent=parseFloat(this.value).toFixed(2)">
<small>কম = ধীর ও স্পষ্ট</small>

<label>স্থিরতা: <span id="tv">0.50</span></label>
<input type="range" name="temperature" min="0.3" max="0.9" step="0.05" value="0.5"
 oninput="document.getElementById('tv').textContent=parseFloat(this.value).toFixed(2)">
<small>কম = উচ্চারণ বেশি স্থির, বেশি = বেশি প্রাণবন্ত</small>

<button type="submit" class="clone-btn">নিজের কণ্ঠে ভয়েস তৈরি করুন</button>
</form>
</div>

</body>
</html>
"""


# ---------- লেখা ছোট ছোট অংশে ভাগ করার ফাংশন ----------

def clean_text(text):
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def split_text(text, max_len=120):
    """বাক্য অনুযায়ী ভাগ করে; বড় বাক্য কমা/স্পেসে ভাঙে।"""
    text = clean_text(text)
    # দাড়ি, ?, !, নতুন লাইনে ভাগ (চিহ্ন রেখে)
    sentences = re.split(r"(?<=[।?!\.])\s+|\n+", text)
    sentences = [s.strip() for s in sentences if s.strip()]

    chunks = []
    for s in sentences:
        if len(s) <= max_len:
            chunks.append(s)
            continue
        # বড় বাক্য: কমা বা স্পেসে ভাঙা
        parts = re.split(r"(?<=[,;:])\s+", s)
        buf = ""
        for p in parts:
            if len(p) > max_len:
                words = p.split(" ")
                for w in words:
                    if len(buf) + len(w) + 1 > max_len and buf:
                        chunks.append(buf.strip())
                        buf = ""
                    buf += w + " "
            elif len(buf) + len(p) + 1 > max_len and buf:
                chunks.append(buf.strip())
                buf = p + " "
            else:
                buf += p + " "
        if buf.strip():
            chunks.append(buf.strip())

    # শেষে দাড়ি না থাকলে যোগ করা, যাতে শেষ শব্দ গিলে না ফেলে
    fixed = []
    for c in chunks:
        if c[-1] not in "।?!.,":
            c += "।"
        fixed.append(c)
    return fixed


# ---------- সাধারণ ভয়েস (edge-tts) ----------

async def create_audio(text, voice, pitch, rate, output_path):
    communicate = edge_tts.Communicate(text, voice, pitch=pitch, rate=rate)
    await communicate.save(output_path)


@app.route("/", methods=["GET"])
def home():
    return render_template_string(HTML_PAGE)


@app.route("/generate", methods=["POST"])
def generate():
    text = request.form.get("text", "").strip()
    voice = request.form.get("voice", "bn-BD-PradeepNeural")
    pitch = request.form.get("pitch", "+0Hz")
    rate = request.form.get("rate", "-10%")

    if not text:
        return "লেখা লিখুন।", 400

    # নতুন লাইনকে বিরতিতে রূপান্তর
    text = re.sub(r"\n+", "। ", clean_text(text))

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
            tmp_path = tmp.name

        asyncio.run(create_audio(text, voice, pitch, rate, tmp_path))

        with open(tmp_path, "rb") as f:
            audio_data = f.read()

        return send_file(
            io.BytesIO(audio_data),
            mimetype="audio/mpeg",
            as_attachment=True,
            download_name="bangla_voice.mp3",
        )
    except Exception as e:
        return f"সাধারণ ভয়েস তৈরি হয়নি: {str(e)}", 500
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


# ---------- নিজের কণ্ঠ (Fish Audio) ----------

def fish_tts(chunk, api_key, voice_id, model, speed, temperature):
    payload = {
        "text": chunk,
        "reference_id": voice_id,
        "format": "mp3",
        "mp3_bitrate": 192,
        "chunk_length": 150,
        "normalize": True,
        "latency": "normal",
        "temperature": temperature,
        "top_p": 0.7,
        "prosody": {"speed": speed, "volume": 0},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": model,
    }

    last_error = None
    for _ in range(2):  # একবার ব্যর্থ হলে আবার চেষ্টা
        resp = requests.post(
            "https://api.fish.audio/v1/tts",
            headers=headers,
            json=payload,
            timeout=120,
        )
        if resp.status_code == 200 and resp.content:
            return resp.content
        last_error = f"Fish Audio Error {resp.status_code}: {resp.text[:500]}"
    raise RuntimeError(last_error)


@app.route("/clone", methods=["POST"])
def clone():
    api_key = os.environ.get("FISH_API_KEY")
    voice_id = os.environ.get("FISH_VOICE_ID")
    model = os.environ.get("FISH_MODEL", "s2.1-pro-free")

    if not api_key:
        return "FISH_API_KEY পাওয়া যায়নি।", 500
    if not voice_id:
        return "FISH_VOICE_ID পাওয়া যায়নি।", 500

    text = request.form.get("text", "").strip()
    if not text:
        return "গল্প বা সংলাপ লিখুন।", 400

    try:
        speed = min(max(float(request.form.get("speed", 0.9)), 0.5), 1.5)
        temperature = min(max(float(request.form.get("temperature", 0.5)), 0.1), 1.0)
    except ValueError:
        speed, temperature = 0.9, 0.5

    chunks = split_text(text)
    if not chunks:
        return "গল্প বা সংলাপ লিখুন।", 400

    try:
        audio_parts = [
            fish_tts(c, api_key, voice_id, model, speed, temperature)
            for c in chunks
        ]
        final_audio = b"".join(audio_parts)

        return send_file(
            io.BytesIO(final_audio),
            mimetype="audio/mpeg",
            as_attachment=True,
            download_name="my_cloned_voice.mp3",
        )

    except requests.exceptions.Timeout:
        return "Fish Audio উত্তর দিতে বেশি সময় নিচ্ছে। আবার চেষ্টা করুন।", 504
    except Exception as e:
        return f"নিজের কণ্ঠ তৈরি হয়নি: {str(e)}", 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

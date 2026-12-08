
import asyncio
import os
import re
import tempfile
import subprocess
from pathlib import Path

import requests
import edge_tts
import imageio_ffmpeg

from flask import (
    Flask, request, jsonify, render_template_string, send_file
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024

VOICES = {
    "bn-BD-PradeepNeural": "বাংলাদেশি পুরুষ কণ্ঠ",
    "bn-BD-NabanitaNeural": "বাংলাদেশি নারী কণ্ঠ",
    "bn-IN-BashkarNeural": "ভারতীয় পুরুষ কণ্ঠ",
    "bn-IN-TanishaaNeural": "ভারতীয় নারী কণ্ঠ"
}

EMOTIONS = {
    "normal": "",
    "sad": "[sad] ",
    "crying": "[crying] ",
    "happy": "[happy] ",
    "angry": "[angry] ",
    "loving": "[loving] ",
    "scared": "[scared] ",
    "calm": "[calm] ",
    "whisper": "[whisper] "
}

HTML_PAGE = """
<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>My Bangla Voice AI</title>
<style>
body {
    font-family: sans-serif;
    max-width: 650px;
    margin: 15px auto;
    padding: 12px;
    background: #f1f5f9;
}
.card {
    background: white;
    padding: 18px;
    border-radius: 14px;
    margin-bottom: 18px;
    box-shadow: 0 2px 8px #0001;
}
h2 { color: #166534; }
textarea, select, input, button {
    width: 100%;
    box-sizing: border-box;
    padding: 12px;
    margin: 8px 0;
    border: 1px solid #ccc;
    border-radius: 8px;
    font-size: 16px;
}
textarea { min-height: 130px; }
button {
    background: #15803d;
    color: white;
    border: none;
    font-weight: bold;
}
.clone { background: #2563eb; }
small { color: #555; }
#status { white-space: pre-wrap; }
</style>
</head>
<body>

<h2>🎙️ My Bangla Voice AI</h2>

<div class="card">
<h3>১. সাধারণ বাংলা AI ভয়েস</h3>

<form id="normalForm">
<textarea name="text" maxlength="12000"
placeholder="এখানে বাংলা গল্প বা সংলাপ লিখুন..."
required></textarea>

<label>কণ্ঠ নির্বাচন</label>
<select name="voice">
<option value="bn-BD-PradeepNeural">বাংলাদেশি পুরুষ</option>
<option value="bn-BD-NabanitaNeural">বাংলাদেশি নারী</option>
<option value="bn-IN-BashkarNeural">ভারতীয় পুরুষ</option>
<option value="bn-IN-TanishaaNeural">ভারতীয় নারী</option>
</select>

<label>কথার গতি</label>
<select name="rate">
<option value="-15%">ধীর</option>
<option value="-10%" selected>ধীর ও স্পষ্ট</option>
<option value="+0%">স্বাভাবিক</option>
<option value="+10%">দ্রুত</option>
</select>

<label>পিচ</label>
<select name="pitch">
<option value="-5Hz">ভারী</option>
<option value="+0Hz" selected>স্বাভাবিক</option>
<option value="+5Hz">উঁচু</option>
</select>

<button type="submit">সাধারণ ভয়েস তৈরি করুন</button>
</form>
</div>

<div class="card">
<h3>২. নিজের কণ্ঠে ভয়েস ক্লোন</h3>
<p>Fish Audio-তে সংরক্ষিত তোমার Voice ID ব্যবহার হবে।</p>

<form id="cloneForm">
<textarea name="text" maxlength="12000"
placeholder="এখানে বাংলা গল্প লিখুন..."
required></textarea>

<label>আবেগ</label>
<select name="emotion">
<option value="normal">স্বাভাবিক</option>
<option value="sad">দুঃখ</option>
<option value="crying">কান্না</option>
<option value="happy">খুশি</option>
<option value="angry">রাগ</option>
<option value="loving">ভালোবাসা</option>
<option value="scared">ভয়</option>
<option value="calm">শান্ত</option>
<option value="whisper">ফিসফিস</option>
</select>

<label>কথার গতি</label>
<input type="range" name="speed"
min="0.75" max="1.20" step="0.05" value="0.90">

<label>কণ্ঠের বৈচিত্র্য</label>
<input type="range" name="temperature"
min="0.10" max="0.90" step="0.05" value="0.50">

<button class="clone" type="submit">
নিজের কণ্ঠে ভয়েস তৈরি করুন
</button>
</form>
</div>

<div class="card">
<h3>৩. ভয়েস তৈরির অবস্থা</h3>
<p id="status">এখানে ফলাফল দেখা যাবে।</p>
<a id="download" hidden download="bangla_voice.mp3">
MP3 ডাউনলোড করুন
</a>
</div>

<script>
async function handleForm(formId, endpoint) {
    const form = document.getElementById(formId);
    form.addEventListener("submit", async function(e) {
        e.preventDefault();

        const status = document.getElementById("status");
        const download = document.getElementById("download");

        status.textContent = "ভয়েস তৈরি হচ্ছে। অপেক্ষা করুন...";
        download.hidden = true;

        try {
            const response = await fetch(endpoint, {
                method: "POST",
                body: new FormData(form)
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.error || "ভয়েস তৈরি হয়নি।");
            }

            const blob = await response.blob();
            const url = URL.createObjectURL(blob);

            download.href = url;
            download.hidden = false;
            status.textContent = "ভয়েস তৈরি হয়েছে!";

        } catch (error) {
            status.textContent = "সমস্যা: " + error.message;
        }
    });
}

handleForm("normalForm", "/generate");
handleForm("cloneForm", "/clone");
</script>

</body>
</html>
"""


def clean_text(text):
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_text(text, max_len=500):
    """বাক্য ও শব্দের সীমানা ধরে লেখা ভাগ করে।"""

    text = clean_text(text)

    sentences = re.split(
        r"(?<=[।?!])\s+|\n+",
        text
    )

    chunks = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()

        if not sentence:
            continue

        if len(sentence) <= max_len:
            candidate = (
                current + " " + sentence
            ).strip()

            if len(candidate) <= max_len:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = sentence

            continue

        words = sentence.split()

        for word in words:
            candidate = (current + " " + word).strip()

            if len(candidate) > max_len and current:
                chunks.append(current)
                current = word
            else:
                current = candidate

    if current:
        chunks.append(current)

    return chunks


async def make_edge_audio(text, voice, rate, pitch, output):
    speaker = edge_tts.Communicate(
        text,
        voice,
        rate=rate,
        pitch=pitch
    )

    await speaker.save(str(output))


def fish_tts(text, api_key, voice_id, model,
             speed, temperature):

    payload = {
        "text": text,
        "reference_id": voice_id,
        "format": "mp3",
        "mp3_bitrate": 192,
        "normalize": True,
        "temperature": temperature,
        "top_p": 0.7,
        "prosody": {
            "speed": speed,
            "volume": 0
        }
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": model
    }

    response = requests.post(
        "https://api.fish.audio/v1/tts",
        headers=headers,
        json=payload,
        timeout=180
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Fish Audio Error {response.status_code}: "
            f"{response.text[:400]}"
        )

    if not response.content:
        raise RuntimeError("Fish Audio কোনো অডিও ফেরত দেয়নি।")

    return response.content


def join_mp3_files(files, output):
    """FFmpeg দিয়ে MP3 অংশগুলো পুনরায় encode করে জোড়া লাগায়।"""

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    list_file = output.parent / "audio_list.txt"

    with open(list_file, "w", encoding="utf-8") as f:
        for file in files:
            f.write(f"file '{file.name}'\n")

    result = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_file),
            "-vn",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            str(output)
        ],
        cwd=str(output.parent),
        capture_output=True,
        text=True,
        timeout=300
    )

    if result.returncode != 0:
        raise RuntimeError(
            "অডিও জোড়া লাগানো যায়নি: "
            + result.stderr[-700:]
        )

    if not output.exists() or output.stat().st_size == 0:
        raise RuntimeError("চূড়ান্ত অডিও ফাইল তৈরি হয়নি।")


@app.route("/")
def home():
    return render_template_string(HTML_PAGE)


@app.route("/generate", methods=["POST"])
def generate():

    text = clean_text(request.form.get("text", ""))

    voice = request.form.get(
        "voice", "bn-BD-PradeepNeural"
    )

    rate = request.form.get("rate", "-10%")
    pitch = request.form.get("pitch", "+0Hz")

    if not text:
        return jsonify(error="গল্পের লেখা দিন।"), 400

    if len(text) > 12000:
        return jsonify(error="সর্বোচ্চ ১২,০০০ অক্ষর লিখুন।"), 400

    if voice not in VOICES:
        return jsonify(error="ভয়েস নির্বাচন সঠিক নয়।"), 400

    if rate not in ["-15%", "-10%", "+0%", "+10%"]:
        return jsonify(error="গতি নির্বাচন সঠিক নয়।"), 400

    if pitch not in ["-5Hz", "+0Hz", "+5Hz"]:
        return jsonify(error="পিচ নির্বাচন সঠিক নয়।"), 400

    try:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "normal_voice.mp3"

            text = re.sub(r"\n+", "। ", text)

            asyncio.run(
                make_edge_audio(
                    text, voice, rate, pitch, output
                )
            )

            return send_file(
                output,
                mimetype="audio/mpeg",
                as_attachment=True,
                download_name="bangla_voice.mp3"
            )

    except Exception:
        app.logger.exception("Edge TTS error")
        return jsonify(
            error="সাধারণ ভয়েস তৈরি হয়নি। আবার চেষ্টা করুন।"
        ), 500


@app.route("/clone", methods=["POST"])
def clone():

    api_key = os.environ.get("FISH_API_KEY")
    voice_id = os.environ.get("FISH_VOICE_ID")
    model = os.environ.get("FISH_MODEL", "s3-pro-free")

    if not api_key:
        return jsonify(error="FISH_API_KEY পাওয়া যায়নি।"), 500

    if not voice_id:
        return jsonify(error="FISH_VOICE_ID পাওয়া যায়নি।"), 500

    text = clean_text(request.form.get("text", ""))

    if not text:
        return jsonify(error="গল্পের লেখা দিন।"), 400

    if len(text) > 12000:
        return jsonify(error="সর্বোচ্চ ১২,০০০ অক্ষর লিখুন।"), 400

    try:
        speed = float(request.form.get("speed", 0.9))
        temperature = float(
            request.form.get("temperature", 0.5)
        )

        if not 0.75 <= speed <= 1.20:
            raise ValueError("গতি সীমার বাইরে।")

        if not 0.10 <= temperature <= 0.90:
            raise ValueError("Temperature সীমার বাইরে।")

    except ValueError:
        return jsonify(error="গতি বা Temperature সঠিক নয়।"), 400

    emotion = request.form.get("emotion", "normal")

    if emotion not in EMOTIONS:
        emotion = "normal"

    chunks = split_text(text)

    if not chunks:
        return jsonify(error="গল্পের লেখা পাওয়া যায়নি।"), 400

    try:
        with tempfile.TemporaryDirectory() as folder:

            folder = Path(folder)
            audio_files = []

            for index, chunk in enumerate(chunks):

                directed_text = EMOTIONS[emotion] + chunk

                audio_data = fish_tts(
                    directed_text,
                    api_key,
                    voice_id,
                    model,
                    speed,
                    temperature
                )

                audio_path = folder / f"part_{index:04d}.mp3"
                audio_path.write_bytes(audio_data)

                audio_files.append(audio_path)

            final_audio = folder / "my_voice.mp3"

            join_mp3_files(audio_files, final_audio)

            return send_file(
                final_audio,
                mimetype="audio/mpeg",
                as_attachment=True,
                download_name="my_cloned_voice.mp3"
            )

    except requests.exceptions.Timeout:
        return jsonify(
            error="Fish Audio উত্তর দিতে বেশি সময় নিচ্ছে।"
        ), 504

    except Exception:
        app.logger.exception("Fish Audio clone error")
        return jsonify(
            error="নিজের কণ্ঠ তৈরি হয়নি। Render Logs পরীক্ষা করতে হবে।"
        ), 500


@app.route("/health")
def health():
    return jsonify(status="ok")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

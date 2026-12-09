
import os
import io
import asyncio
import logging
import time
import requests
import edge_tts

from flask import Flask, request, jsonify, render_template_string, send_file

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

logging.basicConfig(level=logging.INFO)

FISH_API_KEY = os.getenv("FISH_API_KEY", "")
FISH_VOICE_ID = os.getenv("FISH_VOICE_ID", "")
FISH_MODEL = os.getenv("FISH_MODEL", "s3-pro-free")

VOICES = {
    "male": "bn-BD-PradeepNeural",
    "female": "bn-BD-NabanitaNeural"
}

HTML = """
<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>My Bangla Voice AI</title>

<style>
body{
    font-family:Arial,sans-serif;
    background:#101827;
    color:white;
    padding:18px
}
.box{
    max-width:600px;
    margin:auto;
    background:#1e293b;
    padding:20px;
    border-radius:14px
}
textarea,select,button,input{
    width:100%;
    box-sizing:border-box;
    padding:13px;
    margin:9px 0;
    border-radius:8px;
    font-size:16px
}
textarea{height:220px}
button{
    background:#16a34a;
    color:white;
    border:0;
    font-weight:bold;
    cursor:pointer
}
button:disabled{
    background:#64748b;
    cursor:not-allowed
}
small{color:#cbd5e1}
</style>
</head>

<body>
<div class="box">

<h2>My Bangla Voice AI</h2>
<p>বাংলা AI ভয়েস তৈরি করুন</p>

<textarea id="text" placeholder="আপনার গল্প এখানে লিখুন..."></textarea>

<label>ভয়েস নির্বাচন</label>
<select id="mode">
<option value="fish">নিজের ক্লোন করা কণ্ঠ (Fish Audio)</option>
<option value="male">বাংলা পুরুষ কণ্ঠ</option>
<option value="female">বাংলা নারী কণ্ঠ</option>
</select>

<label>আবেগ</label>
<select id="emotion">
<option value="normal">স্বাভাবিক</option>
<option value="sad">দুঃখের</option>
<option value="crying">কান্নার</option>
<option value="happy">আনন্দের</option>
<option value="angry">রাগের</option>
<option value="loving">ভালোবাসার</option>
<option value="whisper">ফিসফিস</option>
</select>

<label>গতি</label>
<input id="speed" type="range" min="-30" max="30" value="0">

<button id="generateBtn" onclick="generate()">ভয়েস তৈরি করুন</button>

<p id="status">প্রস্তুত</p>

<audio id="player" controls style="width:100%"></audio>

<a id="download" style="color:#86efac" download="bangla-voice.mp3"></a>

</div>

<script>
async function generate(){

    const text = document.getElementById("text").value.trim();

    if(!text){
        alert("আগে গল্প লিখুন");
        return;
    }

    const status = document.getElementById("status");
    const button = document.getElementById("generateBtn");

    button.disabled = true;
    status.innerText = "ভয়েস তৈরি হচ্ছে, অপেক্ষা করুন...";

    try{

        const response = await fetch("/generate",{
            method:"POST",
            headers:{
                "Content-Type":"application/json"
            },
            body:JSON.stringify({
                text:text,
                mode:document.getElementById("mode").value,
                emotion:document.getElementById("emotion").value,
                speed:Number(document.getElementById("speed").value)
            })
        });

        if(!response.ok){

            const raw = await response.text();
            let errorMessage = "";

            try{
                const err = JSON.parse(raw);
                errorMessage = err.error || "";
            }catch(e){
                errorMessage = "সার্ভার থেকে সঠিক JSON পাওয়া যায়নি। HTTP " + response.status;
            }

            throw new Error(errorMessage || "ভয়েস তৈরি হয়নি। HTTP " + response.status);
        }

        const blob = await response.blob();

        if(blob.size === 0){
            throw new Error("অডিও ফাইল খালি এসেছে। আবার চেষ্টা করুন।");
        }

        const url = URL.createObjectURL(blob);

        const player = document.getElementById("player");
        player.src = url;

        const link = document.getElementById("download");
        link.href = url;
        link.innerText = "MP3 ডাউনলোড করুন";

        status.innerText = "ভয়েস তৈরি সম্পন্ন হয়েছে!";

    }catch(e){

        status.innerText = "সমস্যা: " + e.message;

    }finally{

        button.disabled = false;

    }
}
</script>

</body>
</html>
"""


@app.route("/")
def home():
    return render_template_string(HTML)


def emotion_text(text, emotion):

    tags = {
        "sad": "[sad] ",
        "crying": "[crying] ",
        "happy": "[excited] ",
        "angry": "[angry] ",
        "loving": "[warm] ",
        "whisper": "[whisper] "
    }

    return tags.get(emotion, "") + text


@app.route("/generate", methods=["POST"])
def generate():

    data = request.get_json(silent=True) or {}

    text = data.get("text", "").strip()
    mode = data.get("mode", "fish")
    emotion = data.get("emotion", "normal")

    try:
        speed = int(data.get("speed", 0))
        speed = max(-30, min(30, speed))
    except (ValueError, TypeError):
        speed = 0

    if not text:
        return jsonify(error="গল্পের লেখা দিন।"), 400

    if len(text) > 12000:
        return jsonify(error="১২,০০০ অক্ষরের মধ্যে গল্প দিন।"), 400

    try:

        # FISH AUDIO VOICE
        if mode == "fish":

            if not FISH_API_KEY or not FISH_VOICE_ID:
                return jsonify(
                    error="Render-এ FISH_API_KEY এবং FISH_VOICE_ID সেট করুন।"
                ), 500

            payload = {
                "text": emotion_text(text, emotion),
                "reference_id": FISH_VOICE_ID,
                "format": "mp3"
            }

            headers = {
                "Authorization": "Bearer " + FISH_API_KEY,
                "Content-Type": "application/json",
                "model": FISH_MODEL
            }

            response = None

            # সাময়িক সার্ভার সমস্যায় সর্বোচ্চ ৩ বার চেষ্টা
            for attempt in range(3):

                try:
                    response = requests.post(
                        "https://api.fish.audio/v1/tts",
                        headers=headers,
                        json=payload,
                        timeout=90
                    )

                except requests.exceptions.Timeout:
                    app.logger.error("Fish Audio request timed out")
                    return jsonify(
                        error="Fish Audio উত্তর দিতে বেশি সময় নিচ্ছে। কিছুক্ষণ পর আবার চেষ্টা করুন।"
                    ), 504

                except requests.exceptions.RequestException:
                    app.logger.exception("Fish Audio connection failed")
                    return jsonify(
                        error="Fish Audio সার্ভারের সঙ্গে সংযোগ করা যাচ্ছে না।"
                    ), 502

                if response.status_code == 200:
                    break

                # 503/502/504 হলে আবার চেষ্টা
                if response.status_code in (502, 503, 504) and attempt < 2:
                    app.logger.warning(
                        "Fish Audio temporary error: %s. Retrying...",
                        response.status_code
                    )
                    time.sleep(2)
                    continue

                break

            if response is None or response.status_code != 200:

                status_code = response.status_code if response else 502

                app.logger.error(
                    "Fish Audio error %s: %s",
                    status_code,
                    response.text[:1000] if response else "No response"
                )

                if status_code == 503:
                    message = "Fish Audio সার্ভার এই মুহূর্তে ব্যস্ত বা অনুপলব্ধ। কিছুক্ষণ পর আবার চেষ্টা করুন।"

                elif status_code in (502, 504):
                    message = "Fish Audio সার্ভার থেকে সময়মতো উত্তর পাওয়া যায়নি। আবার চেষ্টা করুন।"

                elif status_code in (401, 403):
                    message = "Fish Audio API Key সঠিক নয় অথবা অনুমতি পাওয়া যাচ্ছে না।"

                else:
                    message = "Fish Audio থেকে অডিও তৈরি হয়নি। HTTP " + str(status_code)

                return jsonify(error=message), 502

            audio = io.BytesIO(response.content)
            audio.seek(0)

            return send_file(
                audio,
                mimetype="audio/mpeg",
                as_attachment=True,
                download_name="bangla-cloned-voice.mp3"
            )

        # BANGLA MALE / FEMALE VOICE
        elif mode in ("male", "female"):

            voice = VOICES[mode]
            rate = f"{speed:+d}%"

            async def make_audio():

                output = io.BytesIO()

                speaker = edge_tts.Communicate(
                    text,
                    voice,
                    rate=rate
                )

                await speaker.save(output)

                return output.getvalue()

            audio_bytes = asyncio.run(make_audio())

            if not audio_bytes:
                return jsonify(error="অডিও তৈরি হয়নি। আবার চেষ্টা করুন।"), 500

            audio = io.BytesIO(audio_bytes)
            audio.seek(0)

            return send_file(
                audio,
                mimetype="audio/mpeg",
                as_attachment=True,
                download_name="bangla-ai-voice.mp3"
            )

        return jsonify(error="ভয়েস নির্বাচন সঠিক নয়।"), 400

    except Exception:

        app.logger.exception("Generation failed")

        return jsonify(
            error="অডিও তৈরিতে সমস্যা হয়েছে। Render Logs পরীক্ষা করতে হবে।"
        ), 500


@app.route("/health")
def health():
    return jsonify(status="ok")


if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
          )
        


import os
import io
import asyncio
import logging
import requests
import edge_tts

from flask import Flask, request, jsonify, render_template_string, send_file

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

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
body{font-family:Arial,sans-serif;background:#101827;color:white;padding:18px}
.box{max-width:600px;margin:auto;background:#1e293b;padding:20px;border-radius:14px}
textarea,select,button{width:100%;box-sizing:border-box;padding:13px;margin:9px 0;border-radius:8px;font-size:16px}
textarea{height:220px}
button{background:#16a34a;color:white;border:0;font-weight:bold}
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

<button onclick="generate()">ভয়েস তৈরি করুন</button>
<p id="status">প্রস্তুত</p>
<audio id="player" controls style="width:100%"></audio>
<a id="download" style="color:#86efac" download="bangla-voice.mp3"></a>
</div>

<script>
async function generate(){
 const text=document.getElementById("text").value.trim();
 if(!text){alert("আগে গল্প লিখুন");return;}

 const status=document.getElementById("status");
 status.innerText="ভয়েস তৈরি হচ্ছে, অপেক্ষা করুন...";

 try{
  const response=await fetch("/generate",{
   method:"POST",
   headers:{"Content-Type":"application/json"},
   body:JSON.stringify({
    text:text,
    mode:document.getElementById("mode").value,
    emotion:document.getElementById("emotion").value,
    speed:Number(document.getElementById("speed").value)
   })
  });

  if(!response.ok){
   const err=await response.json();
   throw new Error(err.error || "ভয়েস তৈরি হয়নি");
  }

  const blob=await response.blob();
  const url=URL.createObjectURL(blob);
  document.getElementById("player").src=url;
  const link=document.getElementById("download");
  link.href=url;
  link.innerText="MP3 ডাউনলোড করুন";
  status.innerText="ভয়েস তৈরি সম্পন্ন হয়েছে!";
 }catch(e){
  status.innerText="সমস্যা: "+e.message;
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
        if mode == "fish":
            if not FISH_API_KEY or not FISH_VOICE_ID:
                return jsonify(error="Render-এ FISH_API_KEY এবং FISH_VOICE_ID সেট করুন।"), 500

            payload = {
                "text": emotion_text(text, emotion),
                "reference_id": FISH_VOICE_ID,
                "format": "mp3"
            }

            response = requests.post(
                "https://api.fish.audio/v1/tts",
                headers={
                    "Authorization": "Bearer " + FISH_API_KEY,
                    "Content-Type": "application/json",
                    "model": FISH_MODEL
                },
                json=payload,
                timeout=300
            )

            if response.status_code != 200:
                app.logger.error("Fish Audio error: %s", response.text[:1000])
                return jsonify(error="Fish Audio থেকে অডিও তৈরি হয়নি। API key, Voice ID বা API সীমা পরীক্ষা করুন।"), 502

            audio = io.BytesIO(response.content)
            audio.seek(0)
            return send_file(
                audio,
                mimetype="audio/mpeg",
                as_attachment=True,
                download_name="bangla-cloned-voice.mp3"
            )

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
        return jsonify(error="অডিও তৈরিতে সমস্যা হয়েছে। Render Logs পরীক্ষা করতে হবে।"), 500

@app.route("/health")
def health():
    return jsonify(status="ok")

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
            )
    


import asyncio
import os
import io
import tempfile
import requests
import msgpack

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
body {
    font-family: sans-serif;
    max-width: 500px;
    margin: 20px auto;
    padding: 15px;
    background: #f4f4f9;
}
.card {
    background: white;
    padding: 15px;
    border-radius: 10px;
    margin-bottom: 20px;
    box-shadow: 0 2px 5px rgba(0,0,0,0.1);
}
textarea, select, input, button {
    width: 100%;
    margin: 8px 0;
    padding: 12px;
    border-radius: 8px;
    border: 1px solid #ccc;
    box-sizing: border-box;
    font-size: 16px;
}
button {
    background: #16a34a;
    color: white;
    font-weight: bold;
    border: none;
    cursor: pointer;
}
.clone-btn {
    background: #2563eb;
}
</style>
</head>
<body>

<h2>🎙️ My Bangla Voice AI</h2>

<div class="card">
<h3>১. সাধারণ বাংলা ভয়েস</h3>
<form method="POST" action="/generate">
<textarea name="text" rows="4"
placeholder="এখানে বাংলা সংলাপ লিখুন..." required></textarea>

<select name="voice">
<option value="bn-BD-PradeepNeural">পুরুষ কণ্ঠ (বাংলাদেশ)</option>
<option value="bn-BD-NabanitaNeural">নারী কণ্ঠ (বাংলাদেশ)</option>
<option value="bn-IN-BashkarNeural">পুরুষ কণ্ঠ (কলকাতা)</option>
<option value="bn-IN-TanishaaNeural">নারী কণ্ঠ (কলকাতা)</option>
</select>

<label>পিচ:</label>
<input type="text" name="pitch" value="+0Hz">

<label>কথার গতি:</label>
<input type="text" name="rate" value="-5%">

<button type="submit">ভয়েস তৈরি ও ডাউনলোড করুন</button>
</form>
</div>

<div class="card">
<h3>২. নিজের কণ্ঠে ভয়েস তৈরি করুন</h3>

<form method="POST" action="/clone" enctype="multipart/form-data">

<label>আপনার রেকর্ড করা ভয়েস (১০-৩০ সেকেন্ড):</label>
<input type="file" name="ref_audio" accept="audio/*" required>

<label>রেকর্ডিংয়ে যে কথাগুলো বলেছেন, সেগুলো লিখুন:</label>
<textarea name="reference_text" rows="3"
placeholder="আপনার রেকর্ড করা কথাগুলো এখানে লিখুন..." required></textarea>

<label>আপনার কণ্ঠে যে নতুন কথা বলাতে চান:</label>
<textarea name="text" rows="4"
placeholder="এখানে নতুন সংলাপ লিখুন..." required></textarea>

<button type="submit" class="clone-btn">
নিজের কণ্ঠে ভয়েস তৈরি করুন
</button>

</form>
</div>
</body>
</html>
"""

async def create_audio(text, voice, pitch, rate, output_path):
    communicate = edge_tts.Communicate(
        text, voice, pitch=pitch, rate=rate
    )
    await communicate.save(output_path)


@app.route("/", methods=["GET"])
def home():
    return render_template_string(HTML_PAGE)


@app.route("/generate", methods=["POST"])
def generate():
    text = request.form.get("text", "")
    voice = request.form.get("voice", "bn-BD-PradeepNeural")
    pitch = request.form.get("pitch", "+0Hz")
    rate = request.form.get("rate", "+0%")

    if not text:
        return "লেখা লিখুন!", 400

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
    tmp.close()

    try:
        asyncio.run(create_audio(text, voice, pitch, rate, tmp.name))
        return send_file(
            tmp.name,
            as_attachment=True,
            download_name="bangla_voice.mp3"
        )
    except Exception as e:
        return f"ভয়েস তৈরি করা যায়নি: {str(e)}", 500


@app.route("/clone", methods=["POST"])
def clone():
    api_key = os.environ.get("FISH_API_KEY")

    if not api_key:
        return "Render-এ FISH_API_KEY সেট করা নেই।", 500

    text = request.form.get("text", "").strip()
    reference_text = request.form.get("reference_text", "").strip()
    audio_file = request.files.get("ref_audio")

    if not text or not reference_text or not audio_file:
        return "অডিও, রেকর্ডিংয়ের লেখা এবং নতুন সংলাপ দিন!", 400

    try:
        audio_bytes = audio_file.read()

        if not audio_bytes:
            return "অডিও ফাইল খালি।", 400

        payload = {
            "text": text,
            "references": [
                {
                    "audio": audio_bytes,
                    "text": reference_text
                }
            ],
            "format": "mp3"
        }

        body = msgpack.packb(payload, use_bin_type=True)

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/msgpack",
            "model": "s2.1-pro-free"
        }

        response = requests.post(
            "https://api.fish.audio/v1/tts",
            headers=headers,
            data=body,
            timeout=180
        )

        if response.status_code != 200:
            return (
                "Fish Audio থেকে ভয়েস তৈরি হয়নি। "
                f"Error {response.status_code}: {response.text[:1500]}"
            ), 500

        return send_file(
            io.BytesIO(response.content),
            mimetype="audio/mpeg",
            as_attachment=True,
            download_name="my_cloned_voice.mp3"
        )

    except Exception as e:
        return f"ভয়েস তৈরিতে সমস্যা হয়েছে: {str(e)}", 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
    


import asyncio
import io
import os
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
<option value="bn-IN-BashkarNeural">পুরুষ কণ্ঠ (ভারত)</option>
<option value="bn-IN-TanishaaNeural">নারী কণ্ঠ (ভারত)</option>
</select>

<label>পিচ:</label>
<input type="text" name="pitch" value="+0Hz">

<label>কথার গতি:</label>
<input type="text" name="rate" value="-5%">

<button type="submit">ভয়েস তৈরি করুন</button>
</form>
</div>

<div class="card">
<h3>২. নিজের কণ্ঠে ভয়েস তৈরি করুন</h3>

<p>তোমার Fish Audio-তে সংরক্ষিত কণ্ঠ ব্যবহার হবে।</p>

<form method="POST" action="/clone">

<textarea name="text" rows="5"
placeholder="এখানে গল্প বা সংলাপ লিখুন..."
required></textarea>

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
        text,
        voice,
        pitch=pitch,
        rate=rate
    )
    await communicate.save(output_path)


@app.route("/", methods=["GET"])
def home():
    return render_template_string(HTML_PAGE)


@app.route("/generate", methods=["POST"])
def generate():
    text = request.form.get("text", "").strip()
    voice = request.form.get("voice", "bn-BD-PradeepNeural")
    pitch = request.form.get("pitch", "+0Hz")
    rate = request.form.get("rate", "-5%")

    if not text:
        return "লেখা লিখুন।", 400

    tmp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False, suffix=".mp3"
        ) as tmp:
            tmp_path = tmp.name

        asyncio.run(
            create_audio(text, voice, pitch, rate, tmp_path)
        )

        with open(tmp_path, "rb") as audio_file:
            audio_data = audio_file.read()

        return send_file(
            io.BytesIO(audio_data),
            mimetype="audio/mpeg",
            as_attachment=True,
            download_name="bangla_voice.mp3"
        )

    except Exception as e:
        return f"সাধারণ ভয়েস তৈরি হয়নি: {str(e)}", 500

    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.route("/clone", methods=["POST"])
def clone():
    api_key = os.environ.get("FISH_API_KEY")
    voice_id = os.environ.get("FISH_VOICE_ID")

    if not api_key:
        return "FISH_API_KEY পাওয়া যায়নি।", 500

    if not voice_id:
        return "FISH_VOICE_ID পাওয়া যায়নি।", 500

    text = request.form.get("text", "").strip()

    if not text:
        return "গল্প বা সংলাপ লিখুন।", 400

    try:
        payload = {
            "text": text,
            "reference_id": voice_id,
            "format": "mp3"
        }

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "model": "s2.1-pro-free"
        }

        response = requests.post(
            "https://api.fish.audio/v1/tts",
            headers=headers,
            json=payload,
            timeout=180
        )

        if response.status_code != 200:
            return (
                f"Fish Audio Error {response.status_code}: "
                f"{response.text[:1500]}"
            ), 500

        if not response.content:
            return "Fish Audio কোনো অডিও পাঠায়নি।", 500

        return send_file(
            io.BytesIO(response.content),
            mimetype="audio/mpeg",
            as_attachment=True,
            download_name="my_cloned_voice.mp3"
        )

    except requests.exceptions.Timeout:
        return "Fish Audio উত্তর দিতে বেশি সময় নিচ্ছে। আবার চেষ্টা করুন।", 504

    except Exception as e:
        return f"নিজের কণ্ঠ তৈরি হয়নি: {str(e)}", 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

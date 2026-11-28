import asyncio
import os
import tempfile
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
        textarea, select, input, button { width: 100%; margin: 10px 0; padding: 12px; border-radius: 8px; border: 1px solid #ccc; box-sizing: border-box; font-size: 16px; }
        button { background: #16a34a; color: white; font-weight: bold; border: none; cursor: pointer; }
    </style>
</head>
<body>
    <h2>🎙️ My Bangla Voice AI</h2>
    <form method="POST" action="/generate">
        <textarea name="text" rows="5" placeholder="এখানে আপনার বাংলা গল্প বা সংলাপ লিখুন..." required></textarea>
        <select name="voice">
            <option value="bn-BD-PradeepNeural">পুরুষ কণ্ঠ (বাংলাদেশ - প্রদীপ)</option>
            <option value="bn-BD-NabanitaNeural">নারী কণ্ঠ (বাংলাদেশ - নবনীতা)</option>
            <option value="bn-IN-BashkarNeural">পুরুষ কণ্ঠ (কলকাতা - ভাস্কর)</option>
            <option value="bn-IN-TanishaaNeural">নারী কণ্ঠ (কলকাতা - তানিশা)</option>
        </select>
        <label>কণ্ঠের পিচ (গভীর বা চিকন করতে: -20Hz থেকে +20Hz):</label>
        <input type="text" name="pitch" value="+0Hz">
        <label>কথার গতি (ধীরে বা দ্রুত করতে: -20% থেকে +20%):</label>
        <input type="text" name="rate" value="-5%">
        <button type="submit">ভয়েস তৈরি ও ডাউনলোড করুন</button>
    </form>
</body>
</html>
"""

async def create_audio(text, voice, pitch, rate, output_path):
    communicate = edge_tts.Communicate(text, voice, pitch=pitch, rate=rate)
    await communicate.save(output_path)

@app.route("/", methods=["GET"])
def home():
    return render_template_string(HTML_PAGE)

@app.route("/generate", methods=["GET", "POST"])
def generate():
    text = request.values.get("text", "")
    voice = request.values.get("voice", "bn-BD-PradeepNeural")
    pitch = request.values.get("pitch", "+0Hz")
    rate = request.values.get("rate", "+0%")
    if not text:
        return {"error": "No text provided"}, 400
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
    tmp.close()
    asyncio.run(create_audio(text, voice, pitch, rate, tmp.name))
    return send_file(tmp.name, as_attachment=True, download_name="bangla_voice.mp3")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


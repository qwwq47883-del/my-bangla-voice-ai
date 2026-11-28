import asyncio
import os
import tempfile
from flask import Flask, request, send_file, render_template_string
import edge_tts
from gradio_client import Client, handle_file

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
        button { background: #16a34a; color: white; font-weight: bold; border: none; cursor: pointer; }
        .clone-btn { background: #2563eb; }
    </style>
</head>
<body>
    <h2>🎙️ My Bangla Voice AI</h2>
    
    <div class="card">
        <h3>১. সাধারণ বাংলা ভয়েস (দ্রুত)</h3>
        <form method="POST" action="/generate">
            <textarea name="text" rows="4" placeholder="এখানে বাংলা সংলাপ লিখুন..." required></textarea>
            <select name="voice">
                <option value="bn-BD-PradeepNeural">পুরুষ কণ্ঠ (বাংলাদেশ - প্রদীপ)</option>
                <option value="bn-BD-NabanitaNeural">নারী কণ্ঠ (বাংলাদেশ - নবনীতা)</option>
                <option value="bn-IN-BashkarNeural">পুরুষ কণ্ঠ (কলকাতা - ভাস্কর)</option>
                <option value="bn-IN-TanishaaNeural">নারী কণ্ঠ (কলকাতা - তানিশা)</option>
            </select>
            <label>পিচ (-20Hz থেকে +20Hz):</label>
            <input type="text" name="pitch" value="+0Hz">
            <label>গতি (-20% থেকে +20%):</label>
            <input type="text" name="rate" value="-5%">
            <button type="submit">ভয়েস তৈরি ও ডাউনলোড করুন</button>
        </form>
    </div>

    <div class="card">
        <h3>২. নিজের কণ্ঠ ক্লোন করুন (টোকেন ছাড়াই)</h3>
        <form method="POST" action="/clone" enctype="multipart/form-data">
            <label>আপনার রেকর্ড করা ভয়েস আপলোড করুন (১০-১৫ সেকেন্ড):</label>
            <input type="file" name="ref_audio" accept="audio/*" required>
            <textarea name="text" rows="4" placeholder="আপনার কণ্ঠে যে সংলাপটি বলাতে চান তা লিখুন..." required></textarea>
            <button type="submit" class="clone-btn">নিজের কণ্ঠে ভয়েস তৈরি করুন</button>
        </form>
    </div>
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

@app.route("/clone", methods=["POST"])
def clone():
    text = request.form.get("text", "")
    audio_file = request.files.get("ref_audio")
    if not text or not audio_file:
        return "অডিও ফাইল এবং লেখা দুটিই দিন!", 400
    
    ref_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    audio_file.save(ref_tmp.name)
    ref_tmp.close()

    errors = []
    # ১. ফ্রি টোকেন-মুক্ত সার্ভার: myshell-ai/OpenVoice
    try:
        client = Client("myshell-ai/OpenVoice")
        result = client.predict(text, "default", handle_file(ref_tmp.name), True, fn_index=0)
        out_audio = result[1] if isinstance(result, (list, tuple)) and len(result) > 1 else (result[0] if isinstance(result, (list, tuple)) else result)
        return send_file(out_audio, as_attachment=True, download_name="my_cloned_voice.wav")
    except Exception as e1:
        errors.append(f"OpenVoice: {str(e1)}")

    # ২. ব্যাকআপ ফ্রি সার্ভার: coqui/xtts
    try:
        client = Client("coqui/xtts")
        result = client.predict(text, "hi", handle_file(ref_tmp.name), None, False, False, False, True, fn_index=0)
        out_audio = result[1] if isinstance(result, (list, tuple)) and len(result) > 1 else (result[0] if isinstance(result, (list, tuple)) else result)
        return send_file(out_audio, as_attachment=True, download_name="my_cloned_voice.wav")
    except Exception as e2:
        errors.append(f"XTTS: {str(e2)}")

    return f"সার্ভার সাময়িকভাবে ব্যস্ত আছে, কিছুক্ষণ পর আবার চেষ্টা করুন। ({' | '.join(errors)})", 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
        

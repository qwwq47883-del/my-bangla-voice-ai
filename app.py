
import asyncio
import re
import uuid
from pathlib import Path

import edge_tts
from flask import Flask, jsonify, render_template, send_from_directory, request
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "outputs"
UPLOAD = BASE / "uploads"

OUTPUT.mkdir(exist_ok=True)
UPLOAD.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024

VOICES = {
    "bn-BD-PradeepNeural": "বাংলা পুরুষ",
    "bn-BD-NabanitaNeural": "বাংলা নারী",
    "bn-IN-BashkarNeural": "ভারতীয় বাংলা পুরুষ",
    "bn-IN-TanishaaNeural": "ভারতীয় বাংলা নারী"
}

EMOTIONS = {
    "normal": (0, 0),
    "sad": (-12, -2),
    "crying": (-18, -3),
    "happy": (8, 2),
    "angry": (12, 3),
    "loving": (-5, 1),
    "scared": (5, 3),
    "calm": (-8, -1)
}


def parse_text(text, default_emotion):
    parts = re.split(
        r'(\[pause\s*:\s*\d+(?:\.\d+)?\]|\[(?:normal|sad|crying|happy|angry|loving|scared|calm)\])',
        text,
        flags=re.I
    )

    result = []
    emotion = default_emotion

    for part in parts:
        if not part:
            continue

        pause = re.fullmatch(
            r'\[pause\s*:\s*(\d+(?:\.\d+)?)\]',
            part,
            flags=re.I
        )

        mood = re.fullmatch(
            r'\[(normal|sad|crying|happy|angry|loving|scared|calm)\]',
            part,
            flags=re.I
        )

        if pause:
            result.append({
                "type": "pause",
                "seconds": min(float(pause.group(1)), 5)
            })

        elif mood:
            emotion = mood.group(1).lower()

        else:
            part = part.strip()
            if part:
                result.append({
                    "type": "text",
                    "text": part,
                    "emotion": emotion
                })

    return result


async def create_audio(parts, voice, speed, pitch, volume):
    from pydub import AudioSegment

    combined = AudioSegment.empty()

    for part in parts:

        if part["type"] == "pause":
            combined += AudioSegment.silent(
                duration=int(part["seconds"] * 1000)
            )
            continue

        base_rate, base_pitch = EMOTIONS.get(
            part["emotion"], (0, 0)
        )

        rate_value = max(-50, min(50, base_rate + speed))
        pitch_value = max(-20, min(20, base_pitch + pitch))

        filename = OUTPUT / f"{uuid.uuid4().hex}.mp3"

        speaker = edge_tts.Communicate(
            part["text"],
            voice,
            rate=f"{rate_value:+d}%",
            pitch=f"{pitch_value:+d}Hz",
            volume=f"{volume:+d}%"
        )

        await speaker.save(str(filename))

        combined += AudioSegment.from_file(
            filename,
            format="mp3"
        )

        filename.unlink(missing_ok=True)

    final_name = f"{uuid.uuid4().hex}.mp3"
    final_path = OUTPUT / final_name

    combined.export(
        final_path,
        format="mp3",
        bitrate="192k"
    )

    return final_name


@app.route("/")
def home():
    return render_template("index.html", voices=VOICES)


@app.route("/api/generate", methods=["POST"])
def generate():

    data = request.get_json(silent=True) or {}

    text = data.get("text", "").strip()
    voice = data.get("voice", "bn-BD-PradeepNeural")
    emotion = data.get("emotion", "normal")

    if not text:
        return jsonify(error="গল্পের লেখা দিন।"), 400

    if len(text) > 12000:
        return jsonify(error="১২,০০০ অক্ষরের মধ্যে গল্প দিন।"), 400

    if voice not in VOICES:
        return jsonify(error="ভয়েস নির্বাচন সঠিক নয়।"), 400

    if emotion not in EMOTIONS:
        emotion = "normal"

    try:
        parts = parse_text(text, emotion)

        filename = asyncio.run(
            create_audio(
                parts,
                voice,
                int(data.get("speed", 0)),
                int(data.get("pitch", 0)),
                int(data.get("volume", 0))
            )
        )

        return jsonify({
            "ok": True,
            "filename": filename,
            "url": f"/audio/{filename}",
            "note": "রেডিমেড বাংলা AI কণ্ঠ তৈরি হয়েছে।"
        })

    except Exception as error:
        app.logger.exception("Audio generation error")
        return jsonify(error=str(error)[:250]), 500


@app.route("/api/voice-reference", methods=["POST"])
def upload_reference():

    audio = request.files.get("audio")

    if not audio:
        return jsonify(error="অডিও নির্বাচন করুন।"), 400

    extension = Path(
        secure_filename(audio.filename)
    ).suffix.lower()

    allowed = {".wav", ".mp3", ".m4a", ".ogg", ".flac"}

    if extension not in allowed:
        return jsonify(error="সঠিক অডিও ফাইল দিন।"), 400

    name = f"reference_{uuid.uuid4().hex}{extension}"

    audio.save(UPLOAD / name)

    return jsonify({
        "ok": True,
        "message": "রেফারেন্স অডিও আপলোড হয়েছে।"
    })


@app.route("/audio/<filename>")
def audio(filename):
    return send_from_directory(
        OUTPUT,
        filename,
        as_attachment=True
    )


@app.route("/health")
def health():
    return jsonify(status="ok")


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(__import__("os").environ.get("PORT", 5000))
    )

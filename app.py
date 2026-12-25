#!/usr/bin/env python3
"""Subtitle translator web app (Flask backend with background translation)."""
import os
import uuid
import threading
import requests as http
from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename
from srt_parser import parse_srt, blocks_to_srt
from ssa_parser import parse_ass, blocks_to_ass, is_ass_filename
from translator import (
    translate_subtitles, load_config, save_config,
    get_api_key, DEFAULT_MODEL, GOOGLE_MODEL, GOOGLE_ENDPOINT,
)

app = Flask(__name__)
app.secret_key = os.urandom(24)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# In-memory job state.
translation_jobs = {}


def mask_key(key: str) -> str:
    return key[:8] + "..." + key[-4:] if len(key) > 12 else "***"


@app.route("/")
def index():
    return render_template("index.html", config=load_config())


@app.route("/api/config", methods=["GET"])
def get_config():
    config = load_config()
    safe_config = config.copy()
    safe_config["api_keys"] = [mask_key(k) for k in config.get("api_keys", [])]
    safe_config["has_api_key"] = bool(get_api_key())
    return jsonify(safe_config)


@app.route("/api/config", methods=["POST"])
def update_config():
    data = request.json or {}
    config = load_config()

    if "api_keys" in data:
        config["api_keys"] = data["api_keys"]
    if "base_url" in data:
        config["base_url"] = data["base_url"]
    if "default_model" in data:
        config["default_model"] = data["default_model"]
    if "batch_size" in data:
        config["batch_size"] = int(data["batch_size"])
    if data.get("provider") in ("openai", "google"):
        config["provider"] = data["provider"]

    save_config(config)
    return jsonify({"ok": True, "message": "Settings saved."})


@app.route("/api/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "No file was uploaded."}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "The file name is empty."}), 400

    if not file.filename.lower().endswith(('.srt', '.ass', '.ssa')):
        return jsonify({"error": "Only SRT and ASS/SSA files are supported."}), 400

    job_id = str(uuid.uuid4())[:8]
    filename = secure_filename(file.filename)
    filepath = os.path.join(UPLOAD_DIR, f"{job_id}_{filename}")
    file.save(filepath)

    filetype = "ass" if is_ass_filename(filename) else "srt"
    header = ""
    try:
        with open(filepath, 'r', encoding='utf-8-sig', errors='replace') as f:
            content = f.read()
        if filetype == "ass":
            header, blocks, _ = parse_ass(content)
        else:
            blocks = parse_srt(content)
    except Exception as e:
        return jsonify({"error": f"Could not read the file: {str(e)}"}), 400

    if not blocks:
        return jsonify({"error": "The file is empty or not a valid subtitle file."}), 400

    translation_jobs[job_id] = {
        "blocks": blocks,
        "filename": filename,
        "filepath": filepath,
        "filetype": filetype,
        "header": header,
        "status": "uploaded",
        "progress": 0,
        "translated_count": 0,
        "total_lines": len(blocks),
    }

    return jsonify({
        "ok": True,
        "job_id": job_id,
        "filename": filename,
        "filetype": filetype,
        "total_lines": len(blocks),
    })


@app.route("/api/translate", methods=["POST"])
def start_translation():
    data = request.json or {}
    job_id = data.get("job_id")

    if not job_id or job_id not in translation_jobs:
        return jsonify({"error": "Job not found."}), 404

    job = translation_jobs[job_id]
    if job["status"] == "translating":
        return jsonify({"error": "This file is already being translated."}), 400

    config = load_config()
    api_key = data.get("api_key") or get_api_key()
    model = data.get("model") or config.get("default_model", DEFAULT_MODEL)
    base_url = data.get("base_url") or config.get("base_url", "https://api.openai.com/v1")
    batch_size = int(data.get("batch_size") or config.get("batch_size", 20))
    provider = data.get("provider") or config.get("provider", "openai")
    target_language = (data.get("target_language") or "Persian").strip()

    if not target_language or len(target_language) > 80:
        return jsonify({"error": "The target language must be 1-80 characters."}), 400
    if not api_key:
        return jsonify({"error": "No API key configured. Add one in Settings."}), 400

    job["status"] = "translating"
    job["target_language"] = target_language
    job["progress"] = 0
    job["translated_count"] = 0
    job["error"] = None

    def progress_callback(current, total, translated, total_lines, error=None):
        job["progress"] = int((current / total) * 100) if total > 0 else 0
        job["translated_count"] = translated
        if error:
            job["status"] = "error"
            job["error"] = error
        elif current >= total:
            job["status"] = "completed"
            job["progress"] = 100

    def run_translation():
        try:
            translate_subtitles(
                blocks=job["blocks"],
                api_key=api_key,
                model=model,
                base_url=base_url,
                batch_size=batch_size,
                progress_callback=progress_callback,
                target_language=target_language,
                provider=provider,
            )
        except Exception as e:
            job["status"] = "error"
            job["error"] = str(e)

    threading.Thread(target=run_translation, daemon=True).start()
    return jsonify({"ok": True, "message": "Translation started."})


@app.route("/api/status/<job_id>")
def get_status(job_id):
    if job_id not in translation_jobs:
        return jsonify({"error": "Job not found."}), 404

    job = translation_jobs[job_id]
    return jsonify({
        "status": job["status"],
        "progress": job["progress"],
        "translated_count": job["translated_count"],
        "total_lines": job["total_lines"],
        "error": job.get("error"),
    })


@app.route("/api/preview/<job_id>")
def get_preview(job_id):
    if job_id not in translation_jobs:
        return jsonify({"error": "Job not found."}), 404

    job = translation_jobs[job_id]
    page = int(request.args.get("page", 0))
    per_page = int(request.args.get("per_page", 50))
    start = page * per_page
    end = start + per_page

    items = [{
        "index": b.index,
        "timestamp": b.timestamp,
        "text": b.text,
        "translation": b.translation,
        "translated": b.translated,
    } for b in job["blocks"][start:end]]

    return jsonify({
        "items": items,
        "total": len(job["blocks"]),
        "page": page,
        "per_page": per_page,
        "total_pages": (len(job["blocks"]) + per_page - 1) // per_page,
    })


@app.route("/api/edit/<job_id>", methods=["POST"])
def edit_translation(job_id):
    if job_id not in translation_jobs:
        return jsonify({"error": "Job not found."}), 404

    data = request.json or {}
    index = data.get("index")
    translation = data.get("translation")

    for b in translation_jobs[job_id]["blocks"]:
        if b.index == index:
            b.translation = translation
            b.translated = True
            break

    return jsonify({"ok": True})


@app.route("/api/download/<job_id>")
def download_sub(job_id):
    if job_id not in translation_jobs:
        return jsonify({"error": "Job not found."}), 404

    job = translation_jobs[job_id]
    filetype = job.get("filetype", "srt")

    if filetype == "ass":
        content = blocks_to_ass(job.get("header", ""), job["blocks"])
        ext = os.path.splitext(job["filename"])[1].lower() or ".ass"
        if ext not in (".ass", ".ssa"):
            ext = ".ass"
    else:
        content = blocks_to_srt(job["blocks"])
        ext = ".srt"

    output_path = os.path.join(UPLOAD_DIR, f"{job_id}_translated{ext}")
    with open(output_path, 'w', encoding='utf-8-sig') as f:
        f.write(content)

    original_name = os.path.splitext(job["filename"])[0]
    return send_file(
        output_path,
        as_attachment=True,
        download_name=f"{original_name}_{job.get('target_language', 'translated')}{ext}",
        mimetype='text/plain',
    )


@app.route("/api/test", methods=["POST"])
def test_connection():
    """Check the provider from the server so the browser never hits CORS."""
    data = request.json or {}
    config = load_config()
    api_key = data.get("api_key") or get_api_key()
    provider = data.get("provider") or config.get("provider", "openai")
    base_url = (data.get("base_url") or config.get("base_url", "https://api.openai.com/v1")).rstrip("/")
    model = data.get("model") or config.get("default_model", DEFAULT_MODEL)

    if not api_key:
        return jsonify({"ok": False, "error": "No API key configured."}), 400

    try:
        if provider == "google":
            model = model if model.startswith("gemini") else GOOGLE_MODEL
            r = http.get(f"{GOOGLE_ENDPOINT}/{model}", params={"key": api_key}, timeout=20)
            if r.status_code == 200:
                display = r.json().get("displayName", model)
                return jsonify({"ok": True, "message": f"Google AI Studio connection successful — {display}"})
            return jsonify({"ok": False, "error": f"Google API returned {r.status_code}: {r.text[:300]}"})

        r = http.get(f"{base_url}/models", headers={"Authorization": f"Bearer {api_key}"}, timeout=20)
        if r.status_code == 200:
            try:
                ids = [m.get("id", "") for m in r.json().get("data", [])][:8]
            except Exception:
                ids = []
            hit = any(model in (i or "") or (i or "") in model for i in ids)
            msg = f"Connection successful — model \"{model}\" " + (
                "is available." if hit else "was not found in the model list (check the name)."
            )
            return jsonify({"ok": True, "message": msg, "models": ", ".join(ids)})
        return jsonify({"ok": False, "error": f"API returned {r.status_code}: {r.text[:300]}"})
    except Exception as e:
        return jsonify({"ok": False, "error": f"Connection failed: {str(e)[:300]}"})


@app.route("/api/keys", methods=["GET"])
def list_keys():
    keys = load_config().get("api_keys", [])
    return jsonify({"keys": [
        {"index": i, "masked": mask_key(k), "has_key": True} for i, k in enumerate(keys) if k
    ]})


@app.route("/api/keys", methods=["POST"])
def add_key():
    key = (request.json or {}).get("key", "").strip()
    if not key:
        return jsonify({"error": "The key is empty."}), 400

    config = load_config()
    config.setdefault("api_keys", []).append(key)
    save_config(config)
    return jsonify({"ok": True, "message": "Key added."})


@app.route("/api/keys/<int:index>", methods=["DELETE"])
def delete_key(index):
    config = load_config()
    keys = config.get("api_keys", [])
    if 0 <= index < len(keys):
        keys.pop(index)
        config["api_keys"] = keys
        save_config(config)
        return jsonify({"ok": True})
    return jsonify({"error": "Key not found."}), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)

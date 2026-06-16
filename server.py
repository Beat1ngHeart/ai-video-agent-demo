"""Flask API 服务器：为前端提供接口"""
import os
import re
import json
import uuid
import shutil
import threading
from pathlib import Path
from flask import Flask, request, jsonify, send_file, send_from_directory
from flask_cors import CORS
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

from src.copywriting_parser import load_copywriting_from_dict
from src.voice_generator import VoiceGenerator
from src.video_generator import make_video_from_scenes
from src.digital_human import DigitalHumanGenerator
from src.prompt_engine import build_prompt_plan, detect_industry

BASE_DIR = Path(__file__).resolve().parent

app = Flask(
    __name__,
    static_folder=str(BASE_DIR / "web" / "dist"),
    static_url_path="",
)
CORS(app)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

tasks = {}
tasks_lock = threading.Lock()
did_semaphore = threading.Semaphore(1)  # 同一时间只允许 1 个 D-ID 任务

OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXT = {"png", "jpg", "jpeg", "webp"}

VOICES = {
    "女声-活力": "zh-CN-XiaoyiNeural",
    "女声-温柔": "zh-CN-XiaoxiaoNeural",
    "男声-沉稳": "zh-CN-YunxiNeural",
    "男声-新闻": "zh-CN-YunjianNeural",
}

MAX_TITLE_LENGTH = 100
MAX_NARRATION_LENGTH = 800


def safe_name(name: str) -> str:
    """清理文件名中的不安全字符"""
    name = re.sub(r'[^\w一-鿿\-]', '_', name)
    return name[:50] or "untitled"


def normalize_generation_settings(settings):
    """在启动后台任务前校验配置，避免无效请求消耗供应商额度。"""
    if settings is None:
        settings = {}
    if not isinstance(settings, dict):
        raise ValueError("生成设置必须是对象")

    use_digital_human = settings.get("useDigitalHuman", False)
    if not isinstance(use_digital_human, bool):
        raise ValueError("数字人模式参数必须是布尔值")

    voice = settings.get("voice", "女声-活力")
    if voice not in VOICES:
        raise ValueError("不支持的语音音色")

    image_url = settings.get("imageUrl", "")
    if image_url is None:
        image_url = ""
    if not isinstance(image_url, str):
        raise ValueError("数字人头像地址必须是字符串")
    image_url = image_url.strip()
    if use_digital_human and not image_url:
        raise ValueError("数字人模式必须选择头像")
    if image_url and not image_url.startswith(("https://", "/uploads/")):
        raise ValueError("数字人头像地址格式无效")

    return {
        "voice": voice,
        "useDigitalHuman": use_digital_human,
        "imageUrl": image_url,
    }


def run_generation_task(task_id, copywriting_data, settings):
    try:
        result_mode = "scene_card"
        warning = None
        with tasks_lock:
            tasks[task_id]["status"] = "processing"
            tasks[task_id]["progress"] = 10
            tasks[task_id]["current_step"] = "解析文案"

        cw = load_copywriting_from_dict(copywriting_data)
        # 自动检测行业（如果前端没传）
        if not cw.industry:
            cw.industry = detect_industry(cw.title + " " + cw.narration)
        name = safe_name(cw.industry or cw.title[:10] or "video")
        voice_name = settings.get("voice", "女声-活力")
        voice_id = VOICES.get(voice_name, "zh-CN-XiaoxiaoNeural")

        # ── 语音 ──
        with tasks_lock:
            tasks[task_id]["progress"] = 20
            tasks[task_id]["current_step"] = "生成语音"

        audio_path = str(OUTPUT_DIR / task_id / "voice" / f"{name}.mp3")
        Path(audio_path).parent.mkdir(parents=True, exist_ok=True)

        use_dh = settings.get("useDigitalHuman")

        # 数字人模式用 D-ID 自带 TTS，不单独生成语音
        if not use_dh:
            voice_gen = VoiceGenerator(voice=voice_name)
            voice_gen.generate(cw.narration, audio_path)

        with tasks_lock:
            tasks[task_id]["progress"] = 40

        # ── 视频 ──
        video_path = str(OUTPUT_DIR / task_id / "video" / f"{name}.mp4")
        Path(video_path).parent.mkdir(parents=True, exist_ok=True)

        if use_dh:
            with tasks_lock:
                tasks[task_id]["current_step"] = "等待 D-ID 资源"
                tasks[task_id]["progress"] = 45
            with did_semaphore:  # 限制并发，防止 D-ID API 限流
                with tasks_lock:
                    tasks[task_id]["current_step"] = "生成数字人视频"
                    tasks[task_id]["progress"] = 50
                try:
                    dh_gen = DigitalHumanGenerator()
                    result_mode = "digital_human"
                    source_url = settings.get(
                        "imageUrl",
                        "https://d-id-public-bucket.s3.us-west-2.amazonaws.com/alice.jpg"
                    )
                    is_local = "/uploads/" in source_url
                    if is_local:
                        filename = Path(source_url.split("/uploads/")[-1].split("?")[0]).name
                        local_path = str(UPLOAD_DIR / filename)
                        if not Path(local_path).exists():
                            raise FileNotFoundError(f"头像文件不存在: {filename}")
                        with tasks_lock:
                            tasks[task_id]["current_step"] = "上传头像到 D-ID"
                        source_url = dh_gen.upload_image(local_path)

                    with tasks_lock:
                        tasks[task_id]["progress"] = 60

                    def did_progress(pct, step):
                        with tasks_lock:
                            tasks[task_id]["progress"] = pct
                            tasks[task_id]["current_step"] = step

                    dh_gen.generate_from_text(
                        source_image_url=source_url,
                        text=cw.narration,
                        output_path=video_path,
                        voice=voice_id,
                        progress_cb=did_progress,
                    )
                except Exception as e:
                    # 数字人失败 → 回退场景卡片
                    result_mode = "scene_card"
                    warning = f"{e}，已自动回退本地模式"
                    with tasks_lock:
                        tasks[task_id]["current_step"] = f"数字人失败，回退场景卡片"
                    if not Path(audio_path).exists():
                        voice_gen = VoiceGenerator(voice=voice_name)
                        voice_gen.generate(cw.narration, audio_path)
                    # 用 prompt_engine 生成多镜头场景
                    plan = build_prompt_plan(cw.title, cw.narration, cw.industry)
                    scenes = [
                        {"scene": s.scene_num, "visual": s.prompt_cn,
                         "text_overlay": "", "duration": s.duration}
                        for s in plan.shots
                    ]
                    make_video_from_scenes(scenes, audio_path, video_path, cw.industry)
        else:
            with tasks_lock:
                tasks[task_id]["current_step"] = "生成场景卡片视频"
                tasks[task_id]["progress"] = 60
            # 用 prompt_engine 生成多镜头场景
            plan = build_prompt_plan(cw.title, cw.narration, cw.industry)
            scenes = [
                {"scene": s.scene_num, "visual": s.prompt_cn,
                 "text_overlay": "", "duration": s.duration}
                for s in plan.shots
            ]
            make_video_from_scenes(scenes, audio_path, video_path, cw.industry)

        with tasks_lock:
            tasks[task_id]["progress"] = 100
            tasks[task_id]["status"] = "done"
            tasks[task_id]["current_step"] = "完成"
            audio_url = None
            if Path(audio_path).exists():
                audio_url = f"/api/download/{task_id}/voice/{name}.mp3"
            tasks[task_id]["results"] = {
                "audio": audio_url,
                "video": f"/api/download/{task_id}/video/{name}.mp4",
                "title": cw.title,
                "mode": result_mode,
                "warning": warning,
                "provider_failed": bool(warning),
            }

    except Exception as e:
        with tasks_lock:
            tasks[task_id]["status"] = "error"
            tasks[task_id]["error"] = str(e)
            tasks[task_id]["current_step"] = "失败"
        # 清理失败的文件
        task_dir = OUTPUT_DIR / task_id
        if task_dir.exists():
            shutil.rmtree(task_dir, ignore_errors=True)


# ─── Routes ───

@app.route("/")
def index():
    if not (Path(app.static_folder) / "index.html").exists():
        return jsonify({
            "error": "前端尚未构建",
            "hint": "请先在 web 目录执行 npm install && npm run build",
        }), 503
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "digital_human_configured": bool(os.getenv("DID_API_KEY")),
        "task_count": len(tasks),
    })


@app.route("/api/voices")
def get_voices():
    return jsonify(list(VOICES.keys()))


@app.route("/api/upload-avatar", methods=["POST"])
def upload_avatar():
    if "file" not in request.files:
        return jsonify({"error": "没有文件"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "未选择文件"}), 400

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXT:
        return jsonify({"error": f"不支持的格式，仅支持: {', '.join(ALLOWED_EXT)}"}), 400

    try:
        image = Image.open(file.stream)
        image.verify()
        file.stream.seek(0)
    except (UnidentifiedImageError, OSError):
        return jsonify({"error": "文件内容不是有效图片"}), 400

    filename = f"avatar_{uuid.uuid4().hex[:12]}.{ext}"
    filepath = UPLOAD_DIR / filename
    file.save(str(filepath))

    return jsonify({"url": f"/uploads/{filename}", "filename": filename})


@app.route("/uploads/<filename>")
def serve_upload(filename):
    return send_from_directory(str(UPLOAD_DIR), secure_filename(filename))


@app.route("/api/prompt-preview", methods=["POST"])
def prompt_preview():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "请求体必须是 JSON"}), 400
    title = data.get("title", "")
    narration = data.get("narration", "")
    industry = data.get("industry")
    if not narration:
        return jsonify({"error": "缺少文案内容"}), 400

    plan = build_prompt_plan(title, narration, industry)
    return jsonify({
        "title": plan.title,
        "industry": plan.industry,
        "total_duration": plan.total_duration,
        "style_notes": plan.style_notes,
        "shots": [
            {"scene": s.scene_num, "duration": s.duration,
             "prompt": s.prompt, "prompt_cn": s.prompt_cn,
             "camera": s.camera, "lighting": s.lighting}
            for s in plan.shots
        ],
    })


@app.route("/api/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "请求体必须是 JSON"}), 400
    copywriting = data.get("copywriting")
    try:
        settings = normalize_generation_settings(data.get("settings", {}))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if settings["useDigitalHuman"] and not os.getenv("DID_API_KEY"):
        return jsonify({"error": "未配置 D-ID API Key，请先检查 .env"}), 400
    if not isinstance(copywriting, dict):
        return jsonify({"error": "缺少文案数据"}), 400
    title = copywriting.get("title", "")
    narration = copywriting.get("narration", "")
    if not isinstance(title, str) or not title.strip():
        return jsonify({"error": "标题不能为空"}), 400
    if not isinstance(narration, str) or not narration.strip():
        return jsonify({"error": "文案内容不能为空"}), 400
    if len(title.strip()) > MAX_TITLE_LENGTH:
        return jsonify({"error": f"标题不能超过 {MAX_TITLE_LENGTH} 个字符"}), 400
    if len(narration.strip()) > MAX_NARRATION_LENGTH:
        return jsonify({"error": f"文案不能超过 {MAX_NARRATION_LENGTH} 个字符"}), 400

    copywriting = {
        **copywriting,
        "title": title.strip(),
        "narration": narration.strip(),
    }

    task_id = uuid.uuid4().hex[:12]
    with tasks_lock:
        tasks[task_id] = {
            "id": task_id,
            "status": "pending",
            "progress": 0,
            "current_step": "等待中",
            "results": None,
            "error": None,
            "settings": settings.copy(),
        }

    thread = threading.Thread(
        target=run_generation_task,
        args=(task_id, copywriting, settings),
        daemon=True,
    )
    thread.start()
    return jsonify({"task_id": task_id})


@app.route("/api/status/<task_id>")
def get_status(task_id):
    with tasks_lock:
        task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "任务不存在"}), 404
    return jsonify(task)


@app.route("/api/download/<task_id>/<path:filepath>")
def download(task_id, filepath):
    # 路径安全校验：防止路径穿越
    try:
        task_dir = (OUTPUT_DIR / task_id).resolve()
        file_path = (task_dir / filepath).resolve()
        if not file_path.is_relative_to(task_dir):
            return jsonify({"error": "禁止访问"}), 403
    except (ValueError, OSError):
        return jsonify({"error": "无效路径"}), 400

    if not file_path.exists():
        return jsonify({"error": "文件不存在"}), 404
    return send_file(str(file_path))


@app.route("/api/sample")
def get_sample():
    sample_path = BASE_DIR / "samples" / "sample_copywriting.json"
    if sample_path.exists():
        with open(sample_path, "r", encoding="utf-8") as f:
            return jsonify(json.load(f))
    return jsonify([])


if __name__ == "__main__":
    print("启动 API 服务器: http://localhost:5001")
    app.run(host="0.0.0.0", port=5001, debug=False)

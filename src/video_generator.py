"""视频生成模块：Pillow 场景卡片 + moviepy 合成（完全免费，本地运行）"""
from pathlib import Path
from typing import Optional
from PIL import Image, ImageDraw, ImageFont
import numpy as np

# 竖屏尺寸
WIDTH, HEIGHT = 1080, 1920

# 每个行业的配色
INDUSTRY_COLORS = {
    "美妆": ("#FFB6C1", "#FF69B4", "#FFFFFF"),
    "餐饮": ("#FFA07A", "#FF4500", "#FFFFFF"),
    "教育": ("#87CEEB", "#4169E1", "#FFFFFF"),
    "科技": ("#98FB98", "#2E8B57", "#FFFFFF"),
    "default": ("#E8E8E8", "#333333", "#FFFFFF"),
}


def get_font(size: int):
    """加载中文字体，优先用系统字体"""
    font_paths = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    for fp in font_paths:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def make_scene_card(
    scene_num: int,
    visual_desc: str,
    text_overlay: str,
    industry: str = "default",
    duration: int = 5,
) -> np.ndarray:
    """
    生成单帧场景卡片（numpy 数组，moviepy 可直接用）

    Returns:
        numpy array of shape (HEIGHT, WIDTH, 3), dtype uint8
    """
    colors = INDUSTRY_COLORS.get(industry, INDUSTRY_COLORS["default"])
    bg_color, accent_color, text_color = colors

    img = Image.new("RGB", (WIDTH, HEIGHT), bg_color)
    draw = ImageDraw.Draw(img)

    # 顶部标题栏
    draw.rectangle([(0, 0), (WIDTH, 120)], fill=accent_color)
    title_font = get_font(48)
    draw.text((40, 30), f"镜头 {scene_num}", fill=text_color, font=title_font)

    # 中间主视觉描述区
    desc_font = get_font(56)
    # 文字自动换行
    margin = 80
    max_width = WIDTH - margin * 2
    lines = _wrap_text(visual_desc, desc_font, max_width)
    y = 300
    for line in lines:
        draw.text((margin, y), line, fill=accent_color, font=desc_font)
        y += 75

    # 中间分割线
    draw.line([(100, y + 40), (WIDTH - 100, y + 40)], fill=accent_color, width=3)

    # 文字叠层区
    if text_overlay:
        overlay_font = get_font(72)
        overlay_lines = _wrap_text(text_overlay, overlay_font, max_width)
        oy = y + 100
        for line in overlay_lines:
            # 居中
            bbox = draw.textbbox((0, 0), line, font=overlay_font)
            tw = bbox[2] - bbox[0]
            x = (WIDTH - tw) // 2
            draw.text((x, oy), line, fill=accent_color, font=overlay_font)
            oy += 95

    # 底部信息栏
    draw.rectangle([(0, HEIGHT - 100), (WIDTH, HEIGHT)], fill=accent_color)
    info_font = get_font(36)
    draw.text((40, HEIGHT - 75), f"场景 {scene_num} · {duration}秒", fill=text_color, font=info_font)

    return np.array(img)


def _wrap_text(text: str, font, max_width: int) -> list:
    """按最大宽度自动换行"""
    lines = []
    current = ""
    for char in text:
        test = current + char
        try:
            bbox = font.getbbox(test)
            w = bbox[2] - bbox[0]
        except Exception:
            w = len(test) * 20
        if w > max_width and current:
            lines.append(current)
            current = char
        else:
            current = test
    if current:
        lines.append(current)
    return lines


def make_video_from_scenes(
    scenes: list[dict],
    audio_path: Optional[str],
    output_path: str,
    industry: str = "default",
    fps: int = 1,
) -> str:
    """
    用 moviepy 把多个场景卡片 + 语音合成一个 .mp4 视频

    Args:
        scenes: [{"scene": int, "visual": str, "text_overlay": str, "duration": int}]
        audio_path: 语音文件路径（可选）
        output_path: 输出 .mp4 路径
        industry: 行业（决定配色）
        fps: 帧率（场景卡片是静态的，1fps 够用）

    Returns:
        输出文件路径
    """
    from moviepy import ImageClip, AudioFileClip, concatenate_videoclips

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    clips = []
    for s in scenes:
        frame = make_scene_card(
            scene_num=s["scene"],
            visual_desc=s["visual"],
            text_overlay=s.get("text_overlay", ""),
            industry=industry,
            duration=s["duration"],
        )
        clip = ImageClip(frame).with_duration(s["duration"])
        clips.append(clip)

    video = concatenate_videoclips(clips, method="compose")

    # 如果有音频，叠加进去
    if audio_path and Path(audio_path).exists():
        audio = AudioFileClip(audio_path)
        # 视频时长对齐音频（取较短的）
        final_duration = min(video.duration, audio.duration)
        video = video.with_duration(final_duration)
        audio = audio.with_duration(final_duration)
        video = video.with_audio(audio)

    video.write_videofile(
        str(out),
        fps=fps,
        codec="libx264",
        audio_codec="aac",
        logger=None,  # 不输出 moviepy 的进度条
    )

    return str(out)

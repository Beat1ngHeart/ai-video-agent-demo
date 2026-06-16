"""Prompt 引擎：文案 → 分镜 → 专业级视频生成 prompt

不依赖外部 LLM API，纯本地逻辑：
1. 文案分段（按句号/问号/感叹号拆分）
2. 行业识别（从关键词匹配）
3. 视觉风格映射（行业 → 镜头语言/灯光/色调）
4. 组装为 D-ID / 可灵 / 通义万相等模型可用的 prompt
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional


# ─── 行业视觉风格库 ───
INDUSTRY_STYLES = {
    "美妆": {
        "palette": "soft pink, warm beige, clean white",
        "lighting": "soft ring light, beauty lighting, gentle shadows",
        "camera": "close-up face shot, beauty commercial style",
        "bg": "clean vanity table, soft-focus background, luxury cosmetics",
        "mood": "elegant, feminine, aspirational",
    },
    "餐饮": {
        "palette": "warm orange, rich brown, vibrant food colors",
        "lighting": "warm ambient lighting, golden hour glow",
        "camera": "food close-up, shallow depth of field, appetizing angle",
        "bg": "restaurant interior, kitchen background, rustic table",
        "mood": "cozy, inviting, appetizing",
    },
    "教育": {
        "palette": "clean blue, white, professional grey",
        "lighting": "bright studio lighting, even illumination",
        "camera": "medium shot, educational presentation style",
        "bg": "clean office, bookshelf background, modern classroom",
        "mood": "professional, trustworthy, clear",
    },
    "数码": {
        "palette": "dark grey, electric blue, neon accent",
        "lighting": "dramatic side lighting, tech-glow accents",
        "camera": "product showcase angle, dynamic movement",
        "bg": "dark studio, tech workspace, gradient background",
        "mood": "futuristic, premium, high-tech",
    },
    "健身": {
        "palette": "energetic green, white, bold accent",
        "lighting": "bright daylight, energetic studio light",
        "camera": "full body action shot, dynamic angle",
        "bg": "modern gym, outdoor park, home fitness space",
        "mood": "energetic, motivational, powerful",
    },
    "房产": {
        "palette": "warm gold, cream, natural wood",
        "lighting": "natural sunlight, warm interior lighting",
        "camera": "wide angle interior, architectural perspective",
        "bg": "luxury apartment, modern living room, city skyline",
        "mood": "aspirational, spacious, premium",
    },
    "游戏": {
        "palette": "neon purple, electric blue, dark background",
        "lighting": "RGB lighting, dramatic neon glow",
        "camera": "gaming monitor angle, action close-up",
        "bg": "gaming setup, RGB desk, dark room with screens",
        "mood": "exciting, intense, competitive",
    },
    "穿搭": {
        "palette": "fashion-forward, seasonal tones, style contrast",
        "lighting": "fashion photography lighting, soft directional",
        "camera": "full body fashion shot, mirror selfie angle",
        "bg": "boutique interior, street style backdrop, clean studio",
        "mood": "stylish, trendy, confident",
    },
    "default": {
        "palette": "neutral, balanced, professional",
        "lighting": "natural lighting, soft diffused",
        "camera": "medium shot, conversational angle",
        "bg": "clean modern background, minimalist",
        "mood": "friendly, approachable, authentic",
    },
}

# 关键词 → 行业映射
KEYWORD_MAP = {
    "美妆": ["皮肤", "精华", "面霜", "美白", "护肤", "化妆", "口红", "粉底", "面膜", "保湿"],
    "餐饮": ["牛肉面", "餐厅", "排队", "美食", "好吃", "汤", "菜品", "小吃", "火锅", "烧烤"],
    "教育": ["考研", "英语", "学习", "考试", "技巧", "方法", "知识", "课程", "培训", "分数"],
    "数码": ["耳机", "手机", "电脑", "降噪", "音质", "性能", "配置", "测评", "开箱", "性价比"],
    "健身": ["健身", "运动", "减肥", "马甲线", "腹肌", "训练", "动作", "跑步", "瑜伽", "塑形"],
    "房产": ["房子", "买房", "首付", "户型", "学区", "地铁", "楼盘", "装修", "房价", "小区"],
    "游戏": ["游戏", "操作", "团战", "王者", "英雄", "技能", "段位", "排位", "上分", "击杀"],
    "穿搭": ["穿搭", "搭配", "显高", "显瘦", "风格", "衣服", "裙子", "外套", "时尚", "单品"],
}

# 动作/情绪关键词 → 视觉描述
ACTION_MAP = {
    "推荐": "confident recommendation gesture, pointing forward, engaging eye contact",
    "教": "teaching gesture, hand explaining, leaning forward slightly",
    "展示": "presenting product, showing item to camera, demonstration pose",
    "对比": "side-by-side comparison gesture, before and after expression",
    "惊讶": "surprised expression, eyes wide, mouth slightly open, wow reaction",
    "开心": "genuine smile, bright eyes, happy expression, positive energy",
    "思考": "thoughtful expression, hand on chin, looking up contemplating",
    "强调": "emphatic hand gesture, serious expression, leaning toward camera",
}


@dataclass
class ShotPrompt:
    """单个镜头的 prompt"""
    scene_num: int
    duration: int
    prompt: str  # 英文 prompt（给视频生成模型）
    prompt_cn: str  # 中文描述（给前端展示）
    camera: str
    lighting: str


@dataclass
class PromptPlan:
    """完整的 prompt 方案"""
    title: str
    industry: str
    total_duration: int
    shots: List[ShotPrompt] = field(default_factory=list)
    style_notes: str = ""


def detect_industry(text: str) -> str:
    """从文案内容识别行业"""
    scores = {}
    for industry, keywords in KEYWORD_MAP.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            scores[industry] = score
    return max(scores, key=scores.get) if scores else "default"


def detect_actions(text: str) -> List[str]:
    """从文案中检测动作/情绪关键词"""
    actions = []
    for keyword, desc in ACTION_MAP.items():
        if keyword in text:
            actions.append(desc)
    return actions


def split_into_scenes(narration: str) -> List[str]:
    """将口述文案按语义拆分为多个镜头段落"""
    # 按中文标点分句
    sentences = re.split(r'[。！？!?]', narration)
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        return [narration]

    # 每 1-2 句合并为一个镜头（避免太碎）
    scenes = []
    buffer = ""
    for s in sentences:
        if not buffer:
            buffer = s
        elif len(buffer) + len(s) < 40:  # 短句合并
            buffer += "，" + s
        else:
            scenes.append(buffer)
            buffer = s
    if buffer:
        scenes.append(buffer)

    # 最多拆 6 个镜头
    if len(scenes) > 6:
        merged = []
        chunk = (len(scenes) + 5) // 6
        for i in range(0, len(scenes), chunk):
            merged.append("。".join(scenes[i:i+chunk]) + "。")
        scenes = merged[:6]

    return scenes


def generate_shot_prompt(
    text_cn: str,
    scene_num: int,
    total: int,
    industry: str,
    style: dict,
    title: str = "",
) -> ShotPrompt:
    """为单个镜头生成专业级 prompt"""

    # 检测动作
    actions = detect_actions(text_cn)
    action_desc = actions[0] if actions else "natural speaking expression, looking at camera"

    # 镜头位置
    if scene_num == 1:
        camera = f"opening shot, {style['camera']}, establishing the scene"
        duration = 6
    elif scene_num == total:
        camera = f"closing shot, {style['camera']}, call to action expression"
        duration = 8
    else:
        camera_variants = [
            f"medium close-up, {style['camera']}",
            f"over-the-shoulder angle, {style['camera']}",
            f"straight-on portrait, {style['camera']}",
        ]
        camera = camera_variants[(scene_num - 2) % len(camera_variants)]
        duration = 7

    # 组装英文 prompt
    prompt_parts = [
        f"A professional presenter",
        action_desc,
        style["lighting"],
        camera,
        f"background: {style['bg']}",
        f"color palette: {style['palette']}",
        f"mood: {style['mood']}",
        "high quality, 4K, professional video production",
    ]
    prompt = ", ".join(prompt_parts)

    return ShotPrompt(
        scene_num=scene_num,
        duration=duration,
        prompt=prompt,
        prompt_cn=text_cn,
        camera=camera,
        lighting=style["lighting"],
    )


def build_prompt_plan(
    title: str,
    narration: str,
    industry: Optional[str] = None,
) -> PromptPlan:
    """
    主入口：文案 → 完整 Prompt 方案

    Args:
        title: 视频标题
        narration: 口述文案
        industry: 行业（可选，不传则自动识别）

    Returns:
        PromptPlan 包含所有镜头的 prompt
    """
    # 1. 识别行业
    if not industry:
        industry = detect_industry(title + " " + narration)

    style = INDUSTRY_STYLES.get(industry, INDUSTRY_STYLES["default"])

    # 2. 文案分镜
    scene_texts = split_into_scenes(narration)

    # 3. 为每个镜头生成 prompt
    shots = []
    for i, text in enumerate(scene_texts):
        shot = generate_shot_prompt(
            text_cn=text,
            scene_num=i + 1,
            total=len(scene_texts),
            industry=industry,
            style=style,
            title=title,
        )
        shots.append(shot)

    total_duration = sum(s.duration for s in shots)

    # 4. 风格备注
    style_notes = f"行业: {industry} | 风格: {style['mood']} | 色调: {style['palette']}"

    return PromptPlan(
        title=title,
        industry=industry,
        total_duration=total_duration,
        shots=shots,
        style_notes=style_notes,
    )

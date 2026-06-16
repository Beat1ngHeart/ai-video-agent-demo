"""主流程：串联所有模块"""
from typing import Optional
import yaml
from pathlib import Path
from rich.console import Console
from rich.panel import Panel

from src.copywriting_parser import load_copywriting, Copywriting
from src.voice_generator import VoiceGenerator
from src.video_generator import make_video_from_scenes
from src.digital_human import DigitalHumanGenerator
from src.prompt_engine import build_prompt_plan

console = Console()

CONFIG_PATH = Path(__file__).parent.parent / "config" / "settings.yaml"


def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_single(
    cw: Copywriting,
    voice_gen: VoiceGenerator,
    output_dir: str,
    dh_gen: Optional[DigitalHumanGenerator] = None,
    source_image_url: Optional[str] = None,
):
    """处理单条文案：语音 → 视频（场景卡片 或 数字人）"""
    name = cw.industry or cw.title[:10]
    console.print(f"\n[bold cyan]━━━ 处理: {name} ━━━[/bold cyan]")

    # 数字人服务直接使用文本生成语音，本地模式才预生成音频。
    audio_path = str(Path(output_dir) / "voice" / f"{name}.mp3")
    if not (dh_gen and source_image_url):
        console.print("  [1/2] 生成语音...")
        try:
            voice_gen.generate(cw.narration, audio_path)
            console.print(f"    ✓ 语音已生成: {audio_path}")
        except Exception as e:
            console.print(f"    ✗ 语音生成失败: {e}")
            audio_path = None

    # 2. 生成视频
    console.print("  [2/2] 生成视频...")
    video_path = str(Path(output_dir) / "video" / f"{name}.mp4")

    # 优先用数字人（如果配置了）
    if dh_gen and source_image_url:
        console.print("    模式: 数字人（D-ID）")
        try:
            # 用文案标题+口述作为数字人的说话内容
            text = cw.narration
            dh_gen.generate_from_text(
                source_image_url=source_image_url,
                text=text,
                output_path=video_path,
            )
            size_kb = Path(video_path).stat().st_size / 1024
            console.print(f"    ✓ 数字人视频: {video_path} ({size_kb:.0f}KB)")
        except Exception as e:
            console.print(f"    ✗ 数字人生成失败: {e}")
            console.print("    ↳ 自动回退到本地场景卡片模式")
            if not Path(audio_path).exists():
                try:
                    voice_gen.generate(cw.narration, audio_path)
                except Exception as audio_error:
                    console.print(f"    ✗ 回退语音生成失败: {audio_error}")
                    return {"audio": None, "video": None, "title": cw.title}
            scenes = _build_scenes(cw)
            try:
                make_video_from_scenes(
                    scenes=scenes,
                    audio_path=audio_path,
                    output_path=video_path,
                    industry=cw.industry,
                )
            except Exception as fallback_error:
                console.print(f"    ✗ 回退视频生成失败: {fallback_error}")
                video_path = None
    else:
        # 场景卡片模式（免费，无限量）
        console.print("    模式: 场景卡片（本地生成）")
        scenes = _build_scenes(cw)
        try:
            make_video_from_scenes(
                scenes=scenes,
                audio_path=audio_path,
                output_path=video_path,
                industry=cw.industry,
            )
            size_mb = Path(video_path).stat().st_size / 1024 / 1024
            console.print(f"    ✓ 视频已生成: {video_path} ({size_mb:.1f}MB)")
        except Exception as e:
            console.print(f"    ✗ 视频生成失败: {e}")
            video_path = None

    return {"audio": audio_path, "video": video_path, "title": cw.title}


def _build_scenes(cw: Copywriting) -> list[dict]:
    """优先使用上游分镜；缺失时由本地 Prompt 引擎自动拆分。"""
    if cw.shots:
        return [
            {
                "scene": shot.scene,
                "visual": shot.visual,
                "text_overlay": shot.text_overlay,
                "duration": shot.duration,
            }
            for shot in cw.shots
        ]

    plan = build_prompt_plan(cw.title, cw.narration, cw.industry)
    return [
        {
            "scene": shot.scene_num,
            "visual": shot.prompt_cn,
            "text_overlay": "",
            "duration": shot.duration,
        }
        for shot in plan.shots
    ]


def run_pipeline(
    input_file: str,
    output_dir: str = "output",
    use_digital_human: bool = False,
    source_image_url: Optional[str] = None,
):
    """完整流水线入口"""
    load_config()

    console.print(Panel("[bold]AI 短视频批量生成智能体[/bold]", style="blue"))

    # 加载文案
    console.print(f"\n📂 加载文案: {input_file}")
    copywritings = load_copywriting(input_file)
    console.print(f"   共 {len(copywritings)} 条文案")

    # 初始化语音生成器（Edge TTS，免费）
    voice_gen = VoiceGenerator(voice="女声-活力")
    console.print("✓ Edge TTS 语音模块已就绪（免费）")

    # 初始化数字人生成器（可选）
    dh_gen = None
    if use_digital_human:
        try:
            dh_gen = DigitalHumanGenerator()
            console.print("✓ D-ID 数字人模块已就绪（免费 5 分钟/月）")
        except ValueError as e:
            console.print(f"⚠ 数字人模块未启用: {e}")
            console.print("  将使用场景卡片模式生成视频")

    # 逐条处理
    all_results = []
    for cw in copywritings:
        result = run_single(
            cw, voice_gen, output_dir,
            dh_gen=dh_gen,
            source_image_url=source_image_url,
        )
        all_results.append(result)

    # 汇总
    success = [r for r in all_results if r["video"]]
    console.print(f"\n[bold green]━━━ 完成 ━━━[/bold green]")
    console.print(f"  处理文案: {len(all_results)} 条")
    console.print(f"  成功生成: {len(success)} 条视频")
    console.print(f"  输出目录: {output_dir}/")

    return all_results

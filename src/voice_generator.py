"""语音生成模块：Edge TTS + gTTS 双引擎（自动切换）"""
import os
import asyncio
from pathlib import Path
from typing import Optional

# 中文音色
VOICES = {
    "女声-活力": "zh-CN-XiaoyiNeural",
    "女声-温柔": "zh-CN-XiaoxiaoNeural",
    "男声-沉稳": "zh-CN-YunxiNeural",
    "男声-新闻": "zh-CN-YunjianNeural",
}

DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"

# 启动时检测 Edge TTS 是否可用
_EDGE_AVAILABLE = None


def _check_edge():
    global _EDGE_AVAILABLE
    if _EDGE_AVAILABLE is not None:
        return _EDGE_AVAILABLE
    try:
        import edge_tts
        # 简单检测：能否 import，不发网络请求
        _EDGE_AVAILABLE = True
    except ImportError:
        _EDGE_AVAILABLE = False
    return _EDGE_AVAILABLE


class VoiceGenerator:
    def __init__(self, voice: str = DEFAULT_VOICE, rate: str = "+0%", volume: str = "+0%"):
        self.voice = VOICES.get(voice, voice)
        self.rate = rate
        self.volume = volume

    def generate(self, text: str, output_path: str, **kwargs) -> str:
        """生成语音，Edge TTS 失败自动回退 gTTS"""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        if _check_edge():
            try:
                import edge_tts

                async def _edge():
                    communicate = edge_tts.Communicate(
                        text=text, voice=self.voice,
                        rate=self.rate, volume=self.volume,
                    )
                    await communicate.save(str(out))

                asyncio.run(_edge())
                return str(out)
            except Exception:
                pass  # 回退到 gTTS

        # gTTS 兜底
        from gtts import gTTS
        tts = gTTS(text=text, lang='zh-CN')
        tts.save(str(out))
        return str(out)

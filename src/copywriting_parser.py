"""文案解析模块：读取结构化文案数据"""
import json
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class Shot:
    scene: int
    duration: int
    visual: str
    text_overlay: str = ""


@dataclass
class Copywriting:
    industry: str
    title: str
    narration: str
    shots: list[Shot] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    @property
    def total_duration(self) -> int:
        return sum(s.duration for s in self.shots)


def load_copywriting(filepath: str) -> list[Copywriting]:
    """从 JSON 文件加载文案列表"""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    results = []
    for item in data:
        shots = [Shot(**s) for s in item.get("shots", [])]
        cw = Copywriting(
            industry=item["industry"],
            title=item["title"],
            narration=item["narration"],
            shots=shots,
            tags=item.get("tags", []),
        )
        results.append(cw)

    return results


def load_copywriting_from_dict(data: dict) -> Copywriting:
    """从单个 dict 构造文案对象（智能体接口用）"""
    shots = [Shot(**s) for s in data.get("shots", [])]
    return Copywriting(
        industry=data.get("industry", ""),
        title=data["title"],
        narration=data["narration"],
        shots=shots,
        tags=data.get("tags", []),
    )

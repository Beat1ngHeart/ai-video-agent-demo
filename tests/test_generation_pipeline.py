import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


COPYWRITING = {
    "industry": "教育",
    "title": "测试标题",
    "narration": "这是一段只用于本地回归测试的文案。",
    "shots": [],
}


class FakeDigitalHumanGenerator:
    calls = []
    should_fail = False

    def generate_from_text(
        self,
        source_image_url,
        text,
        output_path,
        voice,
        progress_cb=None,
    ):
        self.__class__.calls.append({
            "image_url": source_image_url,
            "text": text,
            "voice": voice,
        })
        if self.__class__.should_fail:
            raise RuntimeError("模拟供应商失败")
        Path(output_path).write_bytes(b"fake digital human video")
        return output_path


class FakeVoiceGenerator:
    calls = []

    def __init__(self, voice):
        self.voice = voice

    def generate(self, text, output_path):
        self.__class__.calls.append({"voice": self.voice, "text": text})
        Path(output_path).write_bytes(b"fake audio")
        return output_path


def fake_make_video(scenes, audio_path, video_path, industry):
    Path(video_path).write_bytes(b"fake local video")
    return video_path


class GenerationPipelineTests(unittest.TestCase):
    def setUp(self):
        FakeDigitalHumanGenerator.calls = []
        FakeDigitalHumanGenerator.should_fail = False
        FakeVoiceGenerator.calls = []

    def _add_task(self, task_id):
        server.tasks[task_id] = {
            "id": task_id,
            "status": "pending",
            "progress": 0,
            "current_step": "等待中",
            "results": None,
            "error": None,
        }

    def test_two_digital_tasks_keep_independent_avatar_and_voice(self):
        settings_a = {
            "voice": "女声-活力",
            "useDigitalHuman": True,
            "imageUrl": "https://example.com/alice.jpg",
        }
        settings_b = {
            "voice": "男声-沉稳",
            "useDigitalHuman": True,
            "imageUrl": "https://example.com/james.jpg",
        }

        with tempfile.TemporaryDirectory() as temp_dir, \
                patch.object(server, "OUTPUT_DIR", Path(temp_dir)), \
                patch.object(
                    server,
                    "DigitalHumanGenerator",
                    FakeDigitalHumanGenerator,
                ):
            self._add_task("task-a")
            self._add_task("task-b")
            server.run_generation_task("task-a", COPYWRITING, settings_a)
            server.run_generation_task("task-b", COPYWRITING, settings_b)

        self.assertEqual(
            FakeDigitalHumanGenerator.calls,
            [
                {
                    "image_url": "https://example.com/alice.jpg",
                    "text": COPYWRITING["narration"],
                    "voice": "zh-CN-XiaoyiNeural",
                },
                {
                    "image_url": "https://example.com/james.jpg",
                    "text": COPYWRITING["narration"],
                    "voice": "zh-CN-YunxiNeural",
                },
            ],
        )
        self.assertEqual(server.tasks["task-a"]["results"]["mode"], "digital_human")
        self.assertEqual(server.tasks["task-b"]["results"]["mode"], "digital_human")

    def test_local_mode_never_constructs_digital_human_provider(self):
        settings = {
            "voice": "女声-温柔",
            "useDigitalHuman": False,
            "imageUrl": "",
        }

        with tempfile.TemporaryDirectory() as temp_dir, \
                patch.object(server, "OUTPUT_DIR", Path(temp_dir)), \
                patch.object(server, "VoiceGenerator", FakeVoiceGenerator), \
                patch.object(server, "make_video_from_scenes", fake_make_video), \
                patch.object(server, "DigitalHumanGenerator") as digital_provider:
            self._add_task("task-local")
            server.run_generation_task("task-local", COPYWRITING, settings)

        digital_provider.assert_not_called()
        self.assertEqual(FakeVoiceGenerator.calls[0]["voice"], "女声-温柔")
        self.assertEqual(server.tasks["task-local"]["results"]["mode"], "scene_card")

    def test_digital_failure_falls_back_without_second_provider_call(self):
        settings = {
            "voice": "男声-新闻",
            "useDigitalHuman": True,
            "imageUrl": "https://example.com/avatar.jpg",
        }
        FakeDigitalHumanGenerator.should_fail = True

        with tempfile.TemporaryDirectory() as temp_dir, \
                patch.object(server, "OUTPUT_DIR", Path(temp_dir)), \
                patch.object(
                    server,
                    "DigitalHumanGenerator",
                    FakeDigitalHumanGenerator,
                ), \
                patch.object(server, "VoiceGenerator", FakeVoiceGenerator), \
                patch.object(server, "make_video_from_scenes", fake_make_video):
            self._add_task("task-fallback")
            server.run_generation_task("task-fallback", COPYWRITING, settings)

        self.assertEqual(len(FakeDigitalHumanGenerator.calls), 1)
        self.assertEqual(len(FakeVoiceGenerator.calls), 1)
        result = server.tasks["task-fallback"]["results"]
        self.assertEqual(result["mode"], "scene_card")
        self.assertTrue(result["provider_failed"])
        self.assertIn("模拟供应商失败", result["warning"])


if __name__ == "__main__":
    unittest.main()

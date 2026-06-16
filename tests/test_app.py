import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from src.prompt_engine import build_prompt_plan, detect_industry


class PromptEngineTests(unittest.TestCase):
    def test_detects_industry_and_builds_shots(self):
        text = "这款精华可以帮助皮肤保湿，最后记得涂面霜。"
        self.assertEqual(detect_industry(text), "美妆")

        plan = build_prompt_plan("护肤技巧", text)
        self.assertEqual(plan.industry, "美妆")
        self.assertGreaterEqual(len(plan.shots), 1)
        self.assertGreater(plan.total_duration, 0)


class ApiTests(unittest.TestCase):
    def setUp(self):
        server.app.config.update(TESTING=True)
        self.client = server.app.test_client()

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

    def test_generate_validates_title(self):
        response = self.client.post(
            "/api/generate",
            json={"copywriting": {"title": "", "narration": "有效文案"}},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "标题不能为空")

    def test_generate_accepts_valid_task(self):
        with patch.object(server.threading.Thread, "start"):
            response = self.client.post(
                "/api/generate",
                json={
                    "copywriting": {
                        "title": "测试标题",
                        "narration": "测试文案",
                        "shots": [],
                    },
                    "settings": {
                        "voice": "男声-沉稳",
                        "useDigitalHuman": False,
                        "imageUrl": "",
                    },
                },
            )
        self.assertEqual(response.status_code, 200)
        task_id = response.get_json()["task_id"]
        self.assertEqual(
            server.tasks[task_id]["settings"],
            {
                "voice": "男声-沉稳",
                "useDigitalHuman": False,
                "imageUrl": "",
            },
        )

    def test_generate_rejects_invalid_mode_before_starting_thread(self):
        with patch.object(server.threading.Thread, "start") as start:
            response = self.client.post(
                "/api/generate",
                json={
                    "copywriting": {
                        "title": "测试标题",
                        "narration": "测试文案",
                    },
                    "settings": {"useDigitalHuman": "true"},
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("布尔值", response.get_json()["error"])
        start.assert_not_called()

    def test_generate_rejects_unknown_voice_before_starting_thread(self):
        with patch.object(server.threading.Thread, "start") as start:
            response = self.client.post(
                "/api/generate",
                json={
                    "copywriting": {
                        "title": "测试标题",
                        "narration": "测试文案",
                    },
                    "settings": {
                        "voice": "不存在的音色",
                        "useDigitalHuman": False,
                    },
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("音色", response.get_json()["error"])
        start.assert_not_called()

    def test_generate_requires_avatar_for_digital_human(self):
        with patch.object(server.threading.Thread, "start") as start:
            response = self.client.post(
                "/api/generate",
                json={
                    "copywriting": {
                        "title": "测试标题",
                        "narration": "测试文案",
                    },
                    "settings": {
                        "voice": "女声-活力",
                        "useDigitalHuman": True,
                        "imageUrl": "",
                    },
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("必须选择头像", response.get_json()["error"])
        start.assert_not_called()

    def test_generate_rejects_digital_mode_without_api_key(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(server.threading.Thread, "start") as start:
            response = self.client.post(
                "/api/generate",
                json={
                    "copywriting": {
                        "title": "测试标题",
                        "narration": "测试文案",
                    },
                    "settings": {
                        "voice": "女声-活力",
                        "useDigitalHuman": True,
                        "imageUrl": "https://example.com/avatar.jpg",
                    },
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("API Key", response.get_json()["error"])
        start.assert_not_called()

    def test_generate_rejects_insecure_remote_avatar_url(self):
        with patch.object(server.threading.Thread, "start") as start:
            response = self.client.post(
                "/api/generate",
                json={
                    "copywriting": {
                        "title": "测试标题",
                        "narration": "测试文案",
                    },
                    "settings": {
                        "voice": "女声-活力",
                        "useDigitalHuman": True,
                        "imageUrl": "http://example.com/avatar.jpg",
                    },
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("地址格式", response.get_json()["error"])
        start.assert_not_called()

    def test_generate_rejects_oversized_narration(self):
        with patch.object(server.threading.Thread, "start") as start:
            response = self.client.post(
                "/api/generate",
                json={
                    "copywriting": {
                        "title": "测试标题",
                        "narration": "长" * 801,
                    },
                    "settings": {"useDigitalHuman": False},
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("800", response.get_json()["error"])
        start.assert_not_called()

    def test_upload_rejects_fake_image(self):
        response = self.client.post(
            "/api/upload-avatar",
            data={"file": (io.BytesIO(b"not an image"), "avatar.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "文件内容不是有效图片")

    def test_download_cannot_leave_task_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            (output_dir / "task-a").mkdir()
            (output_dir / "task-b").mkdir()
            (output_dir / "task-b" / "secret.txt").write_text("secret")

            with patch.object(server, "OUTPUT_DIR", output_dir):
                response = self.client.get(
                    "/api/download/task-a/../task-b/secret.txt"
                )

        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()

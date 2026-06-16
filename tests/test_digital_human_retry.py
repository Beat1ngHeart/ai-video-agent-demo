import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from src.digital_human import (
    DigitalHumanAPIError,
    DigitalHumanGenerator,
    DigitalHumanTimeoutError,
)


class DigitalHumanRetryTests(unittest.TestCase):
    def setUp(self):
        self.generator = DigitalHumanGenerator(api_key="test-key")

    @patch("src.digital_human.time.sleep")
    def test_poll_recovers_from_temporary_network_error(self, _sleep):
        pending = Mock()
        pending.raise_for_status.return_value = None
        pending.json.return_value = {"status": "created"}

        done = Mock()
        done.raise_for_status.return_value = None
        done.json.return_value = {
            "status": "done",
            "result_url": "https://example.com/video.mp4",
        }

        video = Mock()
        video.content = b"video"
        video.raise_for_status.return_value = None

        self.generator.session.get = Mock(
            side_effect=[
                requests.exceptions.SSLError("temporary TLS error"),
                pending,
                done,
                video,
            ]
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "result.mp4"
            result = self.generator._poll_and_download("talk-id", str(output))

            self.assertEqual(result, str(output))
            self.assertEqual(output.read_bytes(), b"video")

    @patch("src.digital_human.time.sleep")
    def test_poll_stops_after_repeated_network_errors(self, _sleep):
        self.generator.session.get = Mock(
            side_effect=requests.exceptions.SSLError("TLS error")
        )

        with self.assertRaisesRegex(ConnectionError, "连续失败"):
            self.generator._poll_and_download("talk-id", "unused.mp4")

    def test_payment_error_has_friendly_message(self):
        response = Mock()
        response.ok = False
        response.status_code = 402

        with self.assertRaisesRegex(DigitalHumanAPIError, "额度不足"):
            self.generator._raise_api_error(response, "创建视频")

    @patch("src.digital_human.time.sleep")
    def test_timeout_includes_talk_id_and_last_status(self, _sleep):
        pending = Mock()
        pending.ok = True
        pending.json.return_value = {"status": "created"}
        self.generator.session.get = Mock(return_value=pending)

        with self.assertRaises(DigitalHumanTimeoutError) as raised:
            self.generator._poll_and_download("talk-timeout", "unused.mp4")

        self.assertEqual(raised.exception.talk_id, "talk-timeout")
        self.assertEqual(raised.exception.last_status, "created")
        self.assertIn("talk-timeout", str(raised.exception))
        self.assertIn("created", str(raised.exception))


if __name__ == "__main__":
    unittest.main()

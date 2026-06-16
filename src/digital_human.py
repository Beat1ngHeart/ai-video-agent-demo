"""数字人视频生成模块：D-ID API（免费 5 分钟/月）"""
import os
import time
import requests
from pathlib import Path
from typing import Optional, Callable
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv()

DID_API_BASE = "https://api.d-id.com"


class DigitalHumanAPIError(RuntimeError):
    """可直接展示给用户的数字人供应商错误。"""


class DigitalHumanTimeoutError(TimeoutError):
    """D-ID 任务在等待窗口内没有完成。"""

    def __init__(self, talk_id: str, last_status: str):
        self.talk_id = talk_id
        self.last_status = last_status
        super().__init__(
            f"D-ID 生成超时，任务 {talk_id} 最后状态为 "
            f"{last_status or 'unknown'}"
        )


class DigitalHumanGenerator:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("DID_API_KEY")
        if not self.api_key:
            raise ValueError("需要 D-ID API Key（免费注册即可获取）")
        self.session = requests.Session()
        retry = Retry(
            total=3,
            connect=3,
            read=3,
            status=3,
            backoff_factor=1,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET", "HEAD"}),
            raise_on_status=False,
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def _headers(self):
        return {
            "Authorization": f"Basic {self.api_key}",
            "Content-Type": "application/json",
        }

    @staticmethod
    def _raise_api_error(response, action: str) -> None:
        if response.ok:
            return

        messages = {
            400: f"D-ID {action}参数不受支持",
            401: "D-ID API Key 无效或已失效",
            402: "D-ID 账户额度不足或试用已到期",
            403: "D-ID 账户无权使用当前功能",
            429: "D-ID 请求过于频繁，请稍后重试",
        }
        message = messages.get(
            response.status_code,
            f"D-ID {action}失败（HTTP {response.status_code}）",
        )
        raise DigitalHumanAPIError(message)

    def _poll_and_download(
        self,
        talk_id: str,
        output_path: str,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        progress_start: int = 60,
        progress_end: int = 95,
    ) -> str:
        """轮询 D-ID 任务状态，完成后下载视频"""
        consecutive_network_errors = 0
        last_status = ""
        for i in range(60):
            try:
                resp = self.session.get(
                    f"{DID_API_BASE}/talks/{talk_id}",
                    headers=self._headers(),
                    timeout=(10, 30),
                )
            except requests.RequestException as exc:
                consecutive_network_errors += 1
                if progress_cb:
                    progress_cb(
                        progress_start,
                        f"D-ID 网络重连 ({consecutive_network_errors}/5)",
                    )
                if consecutive_network_errors < 5:
                    continue
                raise ConnectionError(
                    "D-ID 网络连接连续失败，请检查网络或稍后重试"
                ) from exc

            consecutive_network_errors = 0
            self._raise_api_error(resp, "查询任务")
            data = resp.json()
            status = data.get("status", "")
            last_status = status

            # 更新进度（线性插值 progress_start → progress_end）
            if progress_cb:
                pct = progress_start + int((progress_end - progress_start) * min(i / 30, 1.0))
                progress_cb(pct, f"D-ID 生成中 ({status})")

            if status == "done":
                video_url = data["result_url"]
                break
            elif status == "error":
                error_detail = data.get("error") or data.get("error_message") or data
                raise DigitalHumanAPIError(
                    f"D-ID 生成失败，任务 {talk_id}: {error_detail}"
                )
            time.sleep(5)
        else:
            raise DigitalHumanTimeoutError(talk_id, last_status)

        # 下载视频
        if progress_cb:
            progress_cb(progress_end, "下载视频中")

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            video_resp = self.session.get(video_url, timeout=(10, 120))
        except requests.RequestException as exc:
            raise ConnectionError("D-ID 视频下载失败，请稍后重试") from exc
        self._raise_api_error(video_resp, "下载视频")
        with open(out, "wb") as f:
            f.write(video_resp.content)

        if progress_cb:
            progress_cb(100, "完成")

        return str(out)

    def generate_from_audio(
        self,
        source_image_url: str,
        audio_url: str,
        output_path: str,
        progress_cb: Optional[Callable[[int, str], None]] = None,
    ) -> str:
        payload = {
            "source_url": source_image_url,
            "script": {"type": "audio", "audio_url": audio_url},
        }
        resp = self.session.post(
            f"{DID_API_BASE}/talks",
            headers=self._headers(), json=payload, timeout=30,
        )
        self._raise_api_error(resp, "创建视频")
        talk_id = resp.json()["id"]
        return self._poll_and_download(talk_id, output_path, progress_cb)

    def generate_from_text(
        self,
        source_image_url: str,
        text: str,
        output_path: str,
        voice: str = "zh-CN-XiaoxiaoNeural",
        progress_cb: Optional[Callable[[int, str], None]] = None,
    ) -> str:
        payload = {
            "source_url": source_image_url,
            "script": {
                "type": "text",
                "input": text,
                "provider": {
                    "type": "microsoft",
                    "voice_id": voice,
                },
            },
        }
        resp = self.session.post(
            f"{DID_API_BASE}/talks",
            headers=self._headers(), json=payload, timeout=30,
        )
        self._raise_api_error(resp, "创建视频")
        talk_id = resp.json()["id"]
        return self._poll_and_download(talk_id, output_path, progress_cb)

    def upload_image(self, image_path: str) -> str:
        with open(image_path, "rb") as f:
            resp = self.session.post(
                f"{DID_API_BASE}/images",
                headers={"Authorization": f"Basic {self.api_key}"},
                files={"image": f},
                timeout=30,
            )
        self._raise_api_error(resp, "上传头像")
        return resp.json()["url"]

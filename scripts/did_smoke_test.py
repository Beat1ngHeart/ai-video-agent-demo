"""
D-ID real API smoke test.

This script creates a real D-ID task and may consume account credits.
Use it only after local tests pass and with a very short text.

Example:
  python scripts/did_smoke_test.py --image avatar.jpg --text "你好，这是一次接口测试。"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.digital_human import DigitalHumanGenerator


def main():
    parser = argparse.ArgumentParser(description="D-ID 真实接口冒烟测试")
    parser.add_argument("--image", required=True, help="头像图片路径")
    parser.add_argument("--text", default=None, help="要让数字人说的话")
    parser.add_argument("--audio", default=None, help="公网可访问的音频 URL")
    parser.add_argument(
        "--output",
        default="output/digital_human_test.mp4",
        help="输出路径",
    )
    parser.add_argument("--api-key", default=None, help="D-ID API Key，或写在 .env")
    args = parser.parse_args()

    if not args.text and not args.audio:
        print("错误：必须提供 --text 或 --audio 参数")
        return 1

    if args.text and len(args.text) > 40:
        print("错误：冒烟测试文案请控制在 40 字以内，避免浪费额度")
        return 1

    try:
        generator = DigitalHumanGenerator(api_key=args.api_key)
    except ValueError as exc:
        print(exc)
        print("请在 D-ID 控制台获取 API Key，并写入 .env：DID_API_KEY=your_key")
        return 1

    print("将上传头像并创建真实 D-ID 任务，这会消耗额度。")
    image_url = generator.upload_image(args.image)
    print(f"头像 URL: {image_url}")

    if args.text:
        result = generator.generate_from_text(
            source_image_url=image_url,
            text=args.text,
            output_path=args.output,
        )
    else:
        result = generator.generate_from_audio(
            source_image_url=image_url,
            audio_url=args.audio,
            output_path=args.output,
        )

    print(f"生成完成: {result}")
    print(f"文件大小: {Path(result).stat().st_size / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

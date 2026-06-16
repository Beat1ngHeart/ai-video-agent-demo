"""
AI 短视频批量生成智能体 - 入口

用法:
  python main.py                                    # 场景卡片模式（免费，无限量）
  python main.py --digital-human                    # 数字人模式（D-ID，免费5分钟/月）
  python main.py --digital-human --image URL        # 指定数字人头像
  python main.py -i your_data.json                  # 指定文案文件
"""
import argparse
from src.pipeline import run_pipeline


def main():
    parser = argparse.ArgumentParser(description="AI 短视频批量生成智能体")
    parser.add_argument(
        "-i", "--input",
        default="samples/sample_copywriting.json",
        help="输入文案 JSON 文件路径",
    )
    parser.add_argument(
        "-o", "--output",
        default="output",
        help="输出目录",
    )
    parser.add_argument(
        "--digital-human",
        action="store_true",
        help="使用 D-ID 数字人模式（需要 DID_API_KEY）",
    )
    parser.add_argument(
        "--image",
        default=None,
        help="数字人头像图片 URL（必须以 .jpg/.png 结尾）",
    )

    args = parser.parse_args()

    # 数字人模式需要头像 URL
    if args.digital_human and not args.image:
        # 使用 D-ID 提供的测试头像
        args.image = "https://d-id-public-bucket.s3.us-west-2.amazonaws.com/alice.jpg"

    run_pipeline(
        input_file=args.input,
        output_dir=args.output,
        use_digital_human=args.digital_human,
        source_image_url=args.image,
    )


if __name__ == "__main__":
    main()

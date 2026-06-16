# AI 数字人批量视频生成 Demo

面向自媒体批量内容生产的求职 Demo。项目模拟“爆款视频爬虫/文案智能体”的下游能力：接收结构化文案，按每条视频独立配置数字人头像、音色和生成模式，批量生成竖屏视频，并在供应商不可用时自动回退到本地场景卡片视频。

## 项目亮点

- 批量任务队列：每条视频独立保存头像、音色、数字人/本地模式，避免批量参数串用。
- 数字人接入：支持 D-ID 文本口播生成、自定义头像上传、状态轮询和视频下载。
- 额度保护：本地校验无效参数；D-ID 超时会返回任务 ID 和最后状态；供应商失败后暂停剩余批次，避免连续消耗额度。
- 本地回退：D-ID 报错、超时或额度不足时，自动生成 TTS + 分镜卡片视频，保证 Demo 闭环可展示。
- Prompt 分镜：根据标题和口播识别行业，生成镜头脚本、画面提示词和预估时长。
- 前端体验：React 三栏工作台，包含形象选择、模板入队、分镜预览、进度展示、成片预览和重试。
- 自动化测试：覆盖 API 校验、路径安全、D-ID 轮询异常、批量参数隔离和供应商失败回退。

## 技术栈

- 前端：React 18 + Vite
- 后端：Flask REST API + 后台线程任务
- 视频：MoviePy
- 语音：Edge TTS / gTTS
- 数字人：D-ID Talks API
- 测试：Python unittest + Node 原生断言

## 架构

```text
React 工作台
   |
   | REST API
   v
Flask 服务
   |
   +-- 文案解析 / 行业识别 / Prompt 分镜
   |
   +-- 数字人模式: 上传头像 -> D-ID 创建任务 -> 轮询 -> 下载视频
   |
   +-- 本地模式: TTS -> 场景卡片视频 -> 成片输出
```

当前任务状态保存在内存中，适合本地演示和面试 Demo。生产环境可替换为 Redis/Celery/RQ，并将 D-ID Provider 扩展为阿里云百炼、通义万相、HeyGen 等供应商。

## 快速启动

环境要求：

- Python 3.9+
- Node.js 18+
- FFmpeg

```bash
cd video-agent

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cd web
npm install
npm run build
cd ..

cp .env.example .env
python3 -B server.py
```

访问：

```text
http://localhost:5001
```

如果不配置 `DID_API_KEY`，请关闭前端“数字人模式”，使用本地场景卡片生成。数字人模式在未配置 Key 时会被后端拒绝，避免误以为已经发起真实生成。

## 环境变量

`.env` 不要提交到 GitHub。

```bash
DID_API_KEY=your_did_api_key_here
```

D-ID Key 不要带 `Basic ` 前缀，代码会自动拼接请求头。

## 本地开发

前后端分离开发：

```bash
# 终端 1
python3 -B server.py

# 终端 2
cd web
npm run dev
```

Vite 开发服务会代理 API 到 Flask。

## API 示例

创建本地视频任务：

```bash
curl -X POST http://localhost:5001/api/generate \
  -H 'Content-Type: application/json' \
  -d '{
    "copywriting": {
      "industry": "美妆",
      "title": "30秒护肤技巧",
      "narration": "今天分享一个简单的护肤方法。",
      "shots": []
    },
    "settings": {
      "voice": "女声-活力",
      "useDigitalHuman": false,
      "imageUrl": ""
    }
  }'
```

查看任务状态：

```bash
curl http://localhost:5001/api/status/<task_id>
```

## CLI 批量生成

```bash
python3 main.py
python3 main.py -i samples/sample_copywriting.json -o output
python3 main.py --digital-human --image https://example.com/avatar.jpg
```

输入 JSON 示例见 `samples/sample_copywriting.json`。

## 测试

所有常规测试都不会调用真实 D-ID 接口。

```bash
PYTHONPYCACHEPREFIX=/private/tmp/video-agent-pycache python3 -B -m unittest discover -s tests -v

cd web
npm test
npm run build
```

真实 D-ID 冒烟测试脚本放在 `scripts/did_smoke_test.py`，会消耗额度。只建议在本地测试全部通过后，用 5-10 秒短文案执行一次。

```bash
python3 scripts/did_smoke_test.py --image avatar.jpg --text "你好，这是一次接口测试。"
```

## GitHub 上传前检查

- 确认 `.env` 未提交。
- 确认 `web/node_modules/`、`web/dist/` 未提交。
- 确认 `output/` 生成视频音频未提交。
- 确认 `uploads/` 自定义人像素材未提交。
- 上传前执行后端测试、前端测试和前端构建。

建议命令：

```bash
git init
git status --short
git add .
git status --short
```

如果 `git status` 中出现 `.env`、`node_modules`、`dist`、`output/*.mp4`、`uploads/*.jpg` 等文件，先检查 `.gitignore`，不要提交。

## 项目边界

- 本项目聚焦“文案到批量视频生成”的下游智能体，不包含上游爬虫和爆款文案生成。
- 本地视频是 Demo 级降级方案，不等同于完整生成式视频模型。
- D-ID 为数字人供应商接入示例，生产环境建议抽象为多 Provider。
- 上传头像、数字人形象、声音和素材需确保拥有合法授权。

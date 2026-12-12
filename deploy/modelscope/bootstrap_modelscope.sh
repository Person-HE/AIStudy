#!/usr/bin/env bash
# AIStudy 魔搭 Notebook 一键部署脚本（CPU 实例 8c32G，Ubuntu）
# 用法：bash deploy/modelscope/bootstrap_modelscope.sh
# 产出：后端 127.0.0.1:8787 + Ollama 本地小模型 + 保活循环
# 数据持久化：/mnt/workspace/aistudy-data（实例重启不丢）
# 注意：实例单次会话最长 10 小时、平台空闲关机——重启后重跑本脚本即可恢复
set -euo pipefail

REPO_DIR=/mnt/workspace/AIStudy
DATA_DIR=/mnt/workspace/aistudy-data
PORT=8787
MODEL_TAG=qwen2.5:1.5b
REPO_URL=https://github.com/Person-HE/AIStudy.git

log() { echo "[aistudy $(date '+%H:%M:%S')] $*"; }

# ---------- 1. 代码 ----------
if [ -d "$REPO_DIR/.git" ]; then
  log "更新代码 $REPO_DIR"
  git -C "$REPO_DIR" fetch --depth 1 origin main || true
  git -C "$REPO_DIR" reset --hard origin/main || true
else
  log "克隆代码 $REPO_URL -> $REPO_DIR"
  rm -rf "$REPO_DIR"
  git clone --depth 1 "$REPO_URL" "$REPO_DIR"
fi

# ---------- 2. 系统依赖：ffmpeg ----------
if ! command -v ffmpeg >/dev/null 2>&1; then
  log "安装 ffmpeg（媒体渲染需要）"
  (apt-get update -qq && apt-get install -y -qq ffmpeg) || log "WARN: ffmpeg 安装失败，媒体任务将不可用，但应用可运行"
fi

# ---------- 3. 中文字体（渲染器只扫描 /usr/share/fonts/truetype/dejavu） ----------
FONT_TARGET=/usr/share/fonts/truetype/dejavu/simhei.ttf
if [ ! -f "$FONT_TARGET" ]; then
  log "下载中文字体（Noto Sans SC，开放版权）-> $FONT_TARGET"
  mkdir -p /usr/share/fonts/truetype/dejavu
  curl -fsSL -o "$FONT_TARGET" \
    "https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/SimplifiedChinese/NotoSansCJKsc-Regular.otf" \
    || curl -fsSL -o "$FONT_TARGET" \
    "https://mirrors.tuna.tsinghua.edu.cn/github-release/adobe-fonts/source-han-sans/LatestRelease/SourceHanSansSC-Regular.otf" \
    || log "WARN: 字体下载失败，媒体画面可能出现方块字"
  fc-cache -f >/dev/null 2>&1 || true
fi

# ---------- 4. Python 环境 ----------
log "创建 venv 并安装后端依赖（首次约 2-5 分钟）"
python3 -m venv "$REPO_DIR/backend/.venv"
"$REPO_DIR/backend/.venv/bin/pip" install -q --upgrade pip
"$REPO_DIR/backend/.venv/bin/pip" install -q -r "$REPO_DIR/backend/requirements.txt"

# ---------- 5. Ollama 本地模型 ----------
if [ ! -x /usr/local/bin/ollama ]; then
  log "安装 Ollama（CPU 推理）"
  curl -fsSL https://ollama.com/download/ollama-linux-amd64.tgz | tar xz -C /usr/local || {
    log "WARN: Ollama 安装失败，AI_BACKEND 将不可用"; }
fi
pkill -f "ollama serve" 2>/dev/null || true
if command -v ollama >/dev/null 2>&1; then
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  sleep 2
  if ! ollama list 2>/dev/null | grep -q "$MODEL_TAG"; then
    log "拉取模型 $MODEL_TAG（约 1GB，首次需要几分钟）"
    ollama pull "$MODEL_TAG"
  fi
fi

# ---------- 6. .env ----------
mkdir -p "$DATA_DIR"
if [ ! -f "$REPO_DIR/backend/.env" ]; then
  log "生成 backend/.env"
  cat > "$REPO_DIR/backend/.env" <<EOF
AI_BACKEND=LOCAL
AI_API_KEY=
AI_BASE_URL=http://127.0.0.1:11434/v1
AI_MODEL=$MODEL_TAG
DATA_DIR=$DATA_DIR
PORT=$PORT
EOF
fi

# ---------- 7. 前端构建（后端自动托管 frontend/dist，单端口 SPA 同源） ----------
if [ ! -f "$REPO_DIR/frontend/dist/index.html" ] || [ -n "$(git -C "$REPO_DIR" status --porcelain 2>/dev/null | head -1)" ]; then
  if ! command -v npm >/dev/null 2>&1; then
    log "安装 Node.js（前端构建需要）"
    (apt-get update -qq && apt-get install -y -qq nodejs npm) || log "WARN: node 安装失败，无法在实例上构建前端"
  fi
  if command -v npm >/dev/null 2>&1; then
    log "构建前端（首次约 2-4 分钟）"
    cd "$REPO_DIR/frontend"
    npm ci --no-audit --no-fund 2>/tmp/npm-install.log || npm install --no-audit --no-fund 2>>/tmp/npm-install.log
    npm run build 2>/tmp/npm-build.log || log "WARN: 前端构建失败，详见 /tmp/npm-build.log"
    cd /
  fi
fi

# ---------- 8. 启动后端（回环绑定，红线不破） ----------
pkill -f "uvicorn app.main:app" 2>/dev/null || true
sleep 1
log "启动后端 127.0.0.1:$PORT（日志: /tmp/aistudy-server.log）"
cd "$REPO_DIR/backend"
nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" \
  > /tmp/aistudy-server.log 2>&1 &
cd /

# ---------- 9. nginx 公网闸（0.0.0.0:8899 -> 127.0.0.1:8787，admin 403） ----------
if [ ! -f /tmp/aistudy_nginx.pid ] || ! pgrep -f "nginx.*aistudy" >/dev/null 2>&1; then
  if ! command -v nginx >/dev/null 2>&1; then
    (apt-get update -qq && apt-get install -y -qq nginx-core) || log "WARN: nginx 安装失败"
  fi
  if command -v nginx >/dev/null 2>&1; then
    nginx -c "$REPO_DIR/deploy/modelscope/nginx.conf"
    log "公网闸 nginx 已启动: 0.0.0.0:8899 -> 127.0.0.1:$PORT（/api/v1/admin/* 一律 403）"
  else
    log "WARN: nginx 不可用，管理接口将随端口映射暴露——请勿映射端口或改用其他方案"
  fi
fi

# ---------- 10. 保活循环（每 120s 自 ping，降低空闲关机概率） ----------
pkill -f "aistudy_keepalive" 2>/dev/null || true
nohup bash -c 'while true; do curl -s -o /dev/null http://127.0.0.1:8899/ || true; echo keepalive $(date +%s); sleep 120; done' \
  >/tmp/aistudy_keepalive.log 2>&1 &

# ---------- 11. 健康检查 ----------
log "等待后端就绪..."
for i in $(seq 1 30); do
  if curl -fsS -o /dev/null "http://127.0.0.1:$PORT/"; then break; fi
  sleep 2
done
if curl -fsS -o /dev/null "http://127.0.0.1:$PORT/"; then
  log "READY ✔ 后端已就绪 127.0.0.1:$PORT"
else
  log "FAIL ✘ 后端未就绪，查看日志: tail -50 /tmp/aistudy-server.log"
  exit 1
fi
if curl -fsS -o /dev/null "http://127.0.0.1:8899/"; then
  log "READY ✔ 公网闸已就绪 0.0.0.0:8899"
else
  log "WARN ✘ 公网闸未就绪（nginx 未生效）"
fi
log "下一步：在 Notebook 右上角「端口映射」开启 8899 端口，把映射公网地址（http://IP:PORT）作为体验地址，并同步更新 Cloudflare Worker 的 UPSTREAM 变量"

import os

# ===== 腾讯 Copilot API 配置 =====
API_KEY = os.getenv("GO_AI_API_KEY", "YOUR_API_KEY_HERE")
API_URL = "https://copilot.tencent.com/v2/chat/completions"
MODEL_NAME = "deepseek-v4-pro"  # 腾讯 Copilot 当前可用模型

# ===== 本地存储路径 =====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STORAGE_DIR = os.path.join(BASE_DIR, "storage", "users")

# ===== 服务配置 =====
HOST = "0.0.0.0"
PORT = 8000

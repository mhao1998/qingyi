"""测试包：在导入任何 app 模块之前，把数据库指到临时目录。

放在包初始化里，是为了让 ``unittest discover``、``-m unittest tests.xxx``
和 IDE 单跑三种方式都先执行这里，避免测试数据写进开发库 data/app.db。

用 mkdtemp 而不是 TemporaryDirectory：Windows 上退出时 SQLite 句柄还没释放，
自动清理会抛 WinError 32，交给系统清理临时目录更稳妥。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="yf_tests_"))
os.environ.setdefault("YF_APP_ENV", "test")
os.environ["YF_DATABASE_PATH"] = str(_TMP_DIR / "api_test.db")
os.environ["YF_CHECKPOINTS_PATH"] = str(_TMP_DIR / "api_checkpoints.db")
os.environ["YF_AUTH_ENABLED"] = "true"
os.environ["YF_AUTH_SECRET"] = "api-test-secret"
os.environ["YF_AUTH_DEFAULT_PASSWORD"] = "qingyi123"
# 测试不请求外网：默认 mock 模式，需要模型能力的用例自行 patch llm.available
os.environ["YF_MODEL_MODE"] = "mock"

"""应用配置。

所有配置统一使用 ``YF_`` 前缀，避免和旧项目环境变量冲突。
默认 Mock 模式 + 本地检索，保证无 Key、无 Docker 也能启动。
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"


class Settings(BaseSettings):
    """运行配置。"""

    app_name: str = "qingyi"
    app_version: str = "0.1.0"
    app_env: str = "local"

    # 模型：mock 不请求外网；live 走 OpenAI 兼容协议（MiMo / Qwen 等）。
    model_mode: Literal["mock", "live"] = "mock"
    model_base_url: str = ""
    model_api_key: str = ""
    model_name: str = ""

    # 项目/环境标识：MCP 管理台按 project_key 区分上游与模型配置，环境变量 YF_PROJECT
    project: str = "default"

    # 任务锁：memory 走进程内锁（单机默认）；redis 走 SET NX PX，支持多实例。
    lock_backend: Literal["memory", "redis"] = "memory"
    redis_url: str = "redis://127.0.0.1:6379/0"
    task_lock_ttl_seconds: float = 300.0

    # 检索：local 用 SQLite FTS5 + 本地向量；milvus 走 Milvus。
    retrieval_backend: Literal["local", "milvus"] = "local"
    milvus_uri: str = "http://127.0.0.1:19530"

    # 混合检索融合：weighted | rrf | wrrf
    fusion_mode: Literal["weighted", "rrf", "wrrf"] = "weighted"
    fusion_dense_weight: float = 0.7
    fusion_rrf_k: int = 60
    mmr_lambda: float = 0.7
    dedup_tag_threshold: float = 0.9

    # 稠密检索层（可替换）：
    #   none   只用语料内词频余弦
    #   hashing 离线确定性向量，无 Key 可用
    #   openai  OpenAI 兼容 /embeddings（默认指向 DashScope 兼容模式）
    embedding_provider: Literal["none", "hashing", "openai"] = "none"
    embedding_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    embedding_model: str = "text-embedding-v3"
    embedding_api_key: str = ""
    embedding_timeout_seconds: float = 8.0
    embedding_batch_size: int = 10
    embedding_dimensions: int = 256

    # 精排层（可替换）：none 保留混合分排序；dashscope 调原生 /rerank
    rerank_provider: Literal["none", "dashscope"] = "none"
    rerank_url: str = (
        "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank"
    )
    rerank_model: str = "gte-rerank-v2"
    rerank_api_key: str = ""
    rerank_timeout_seconds: float = 8.0
    rerank_candidate_k: int = 20

    # 对象存储：local 落 data/objects；tos 预留给真实对象存储。
    object_store: Literal["local", "tos"] = "local"

    # MCP 平台：Agent 作为客户端，通过 Streamable HTTP 调用治理后的工具。
    mcp_platform_url: str = "http://127.0.0.1:8190/mcp"
    mcp_platform_token: str = "yf_mcp_dev_token"
    mcp_platform_timeout: float = 20.0
    mcp_protocol_version: str = "2025-06-18"

    # 知虾（Shopee 市场数据）MCP：作为上游数据源，由业务服务直接调用。
    zhixia_mcp_url: str = "https://api.menglar.com/gateway/ai/mcp/shopee-service/mcp"
    zhixia_api_key: str = ""
    zhixia_timeout: float = 30.0

    # MCP 管理台：上游 API 配置从这里读取，换 Key 无需改 .env、无需重启。
    mcp_admin_url: str = "http://127.0.0.1:8190"
    # MCP 管理台前端页面：打开前先探活，避免点出空白标签页
    mcp_console_url: str = "http://127.0.0.1:5174"
    # 探活地址：本地与浏览器地址一致时留空；容器内需要用服务名探测，浏览器仍打开上面的地址
    mcp_console_probe_url: str = ""
    mcp_admin_internal_token: str = "yf_internal_dev"
    upstream_sync_seconds: float = 30.0

    database_path: Path = DATA_DIR / "app.db"
    checkpoints_path: Path = DATA_DIR / "checkpoints.db"

    # 登录鉴权：开关、签名密钥、令牌有效期与初始管理员。
    auth_enabled: bool = True
    auth_secret: str = "yf-local-dev-secret-change-me"
    auth_token_ttl_minutes: int = 720
    auth_cookie_name: str = "yf_token"
    auth_default_username: str = "admin"
    auth_default_password: str = "qingyi123"

    # 外部依赖降级：任一方不可用时，页面回退到本地快照并把状态标记为 degraded，
    # 而不是整页报错；把 external_fallback 置 false 可让调用方直接拿到错误码。
    external_fallback: bool = True
    zhixia_enabled: bool = True
    amazon_enabled: bool = True

    model_config = SettingsConfigDict(
        # 后加载的文件覆盖前面的：.env 由管理员维护，.env.local 给个人本地调试用
        env_file=(ROOT_DIR / "backend" / ".env", ROOT_DIR / "backend" / ".env.local"),
        env_prefix="YF_",
        extra="ignore",
    )


settings = Settings()

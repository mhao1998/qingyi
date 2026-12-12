# 更新记录

## v0.1.0

首个可交付版本。

- 业务链路：市场机会 → 选品立项 → 产品方案 → 供应商/打样 → Listing/素材 → IP/合规 → 上架 → 在售复盘，8 个前端页面全部可用。
- 后端：FastAPI + LangGraph，54 个 API、41 张表，默认 Mock 模式无 Key 也能启动；登录鉴权、任务锁、证据与引用落库。
- 检索：BM25（中文二元组）+ 可替换 Embedding（`none` / `hashing` / `openai`）+ DashScope 精排，素材 RAG 排序为 `0.7*rerank + 0.3*融合分`。
- 评测：216 素材 / 120 query 的扩展评测集，真实 DashScope 下 embedding+rerank 达到 Recall@5 1.0、NDCG@5 0.9788、MRR 0.9715。
- MCP 中台：Spring Boot + MySQL + Redis，工具目录、参数治理、调用审计与管理台（Vue3）。
- 工程化：一键 `bootstrap.ps1 -Start`、`dev.ps1` 多服务托管、Docker Compose 全栈、`smoke_api.py` / `smoke_ui.py` 冒烟，以及 GitHub Actions 的 CI 与 Smoke 两条流水线。

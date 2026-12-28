# 更新记录

## Unreleased

- 文档补齐：新增 19–24 号技术文档（工序契约、多 Agent 编排与审批、RAG 架构、RAG 评测与实验、失败迭代、可观测性与成本），README 评测章节重写并挂文档索引。
- 口径核对：扩展集实际覆盖 4/9 类素材（生产 `IMAGE_SPEC` 未覆盖）、同义 query 24 条（四类各 6 条）、单测 235 条、工具检索复跑 NDCG@5 0.9469 / Precision@5 0.2341；在 `docs/18` 增加核对章节，历史记录不改。
- 文档复核（2026-12-29）：修正 6 条去背图 Top1 为 `IMAGE_INFO`；补充 hashing 7 条失败与 D 消融 0.9667；修正 RRF 顺序、类型加权/替代类型、`IMAGE_SPEC/IMAGE_SIZE`、MCP 指标 5000 上限、Request/Task 无共同主键、REVISION 非人工改写等口径；更新本地演示库 89.62% 与 MCP 47 次/0%/P95 2214ms。
- README 新增「Agent 工程体系」章节：按工序原子化、编排与 HITL、失败迭代、评测门禁、可观测性五条线，集中说明设计目标、当前落地与边界。
- 检索评测补齐：扩展集新增 Precision@5、HitRate@5，`top_k` 可配；`--sweep` 扫 `top_k × dense_weight`（有 Key 时再扫精排候选数）并输出 CSV。
- 新增 MTEB 三件套导出（`--export-mteb`），qrels 只标相关性、不存答案。
- 新增相对基线门槛：`retrieval_baseline.json` + `--gate`（各指标容差 0.02，Recall@5 红线 0.93），CI 独立步骤执行。
- 管理台 README 补充 MCP 中台四屏与检索评测命令。
- 评测页检索表展示五项指标（Recall / Precision / NDCG / MRR / HitRate）；MCP 中台补 favicon，消除控制台 404。
- 新增工具检索评测：40 条 query 的 qrels + `app.eval.tool_search_eval`，通过 MCP JSON-RPC 调用真实 `search_tools`，复用五项指标并输出明细 JSON；当前配置 Recall@5 1.0、NDCG@5 0.9456。
- 新增 RAGAS 口径生成评测：20 条 Listing 案例（user_input / reference / retrieved_contexts / response），`app.eval.ragas_eval` 计算 Faithfulness 与 AnswerCorrectness，无 live 模型时 SKIP；当前 0.8852 / 0.9215。
- 新增线上监控：`/api/eval/online` 聚合任务统计与 MCP 审计指标（调用量、错误率、P50/P95/P99、每日调用、Top 工具），中台侧由内部接口 `/api/internal/audit-metrics` 提供。
- 新增 bad case 回流：`/api/eval/bad-cases` 与 CSV 导出，覆盖内容改版（REVISION，未区分人工/自动）、失败任务、未处理审核问题；近 7 天审计 235 次调用、错误率 10.21%、P95 469ms（历史窗口）。
- 工作台「系统」分组新增「线上监控」页（`/online`）：调用量 / 错误率 / P95 / 任务完成率四张指标卡，近 7–30 天每日调用趋势、Top 5 高频工具、任务与 Gate 分布、bad case 列表与 CSV 导出。
- 新增应急构建路径 `scripts/rebuild_mcp_image.ps1` + `mcp-platform/Dockerfile.prebuilt`：免 Maven 复用既有 jar 替换前端静态资源，重打包时校验 `static/index.html` 与嵌套 jar 全部 Stored。
- 评测样本场景化：素材侧新增 25 条带 `scenario` / `goal` 的样本（normal / ambiguity / boundary / regression / negative 各 5 条，负向按阈值判拒答）；工具 qrels 扩到 46 条并补负向；两类评测均输出分场景通过率。
- 评测结果落库：`--persist` 写入 `eval_case` / `eval_result`，新增 `/api/eval/history`；任务侧新增 `passed` 判定、失败/警告类型，`/api/eval/tasks-overview` 输出通过率与失败分布，评测页展示「任务通过率与失败分布」「最近评测运行」。
- 新增 `docs/18_评测框架.md`：样本层、分层指标、判定方式、实测结果、门禁与边界一页说明，README 文档索引已挂。

## v0.1.0

首个可交付版本。

- 业务链路：市场机会 → 选品立项 → 产品方案 → 供应商/打样 → Listing/素材 → IP/合规 → 上架 → 在售复盘，8 个前端页面全部可用。
- 后端：FastAPI + LangGraph，54 个 API、41 张表，默认 Mock 模式无 Key 也能启动；登录鉴权、任务锁、证据与引用落库。
- 检索：BM25（中文二元组）+ 可替换 Embedding（`none` / `hashing` / `openai`）+ DashScope 精排，素材 RAG 排序为 `0.7*rerank + 0.3*融合分`。
- 评测：216 素材 / 120 query 的扩展评测集，真实 DashScope 下 embedding+rerank 达到 Recall@5 1.0、NDCG@5 0.9788、MRR 0.9715。
- MCP 中台：Spring Boot + MySQL + Redis，工具目录、参数治理、调用审计与管理台（Vue3）。
- 工程化：一键 `bootstrap.ps1 -Start`、`dev.ps1` 多服务托管、Docker Compose 全栈、`smoke_api.py` / `smoke_ui.py` 冒烟，以及 GitHub Actions 的 CI 与 Smoke 两条流水线。

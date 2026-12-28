# 5–7 分钟 Demo 录制脚本

> 目标：让面试官在 6 分钟内看到**浏览器里的真实交互**，而不是幻灯片。
> 全片不需要剪接，按顺序点即可；每段都给出「点什么、说什么、看到什么算成功」。

## 录制前检查（3 分钟）

```powershell
cd D:\workspace\yf-listing-agent
docker compose ps                      # 7 个服务都应是 Up
curl http://127.0.0.1:8010/health      # model_mode 应为 live（否则 A/B 生成会走模板）
```

- [ ] 工作台 http://127.0.0.1:5173 能登录 `admin / qingyi123`
- [ ] 管理台 http://127.0.0.1:8190 能登录 `demo-admin / admin123`
- [ ] `/tasks` 里有一条 **WAITING_GATE** 的任务（没有就点「新建商品任务」创建一条再运行）
- [ ] 浏览器缩放 100%，窗口 1440×900 以上；关掉无关标签页与通知
- [ ] 提前打开三个标签：5173 工作台、8190 管理台、终端（跑验证命令）

## 分镜（总长约 6 分 30 秒）

| 时间 | 画面 | 操作 | 旁白要点 |
|---|---|---|---|
| 0:00–0:30 | 终端 + README | 终端停在 `docker compose ps` 输出 | 一句话定位：跨境商品开发全链路的多 Agent 平台；技术栈 FastAPI + LangGraph / React / Spring Boot MCP 中台 / MySQL + Redis；一条 compose 起 7 个服务 |
| 0:30–1:30 | 工作台 `/tasks` | 指分页「共 N 个任务」，点进一条任务，看概览、Gate 进度、时间线 | 业务主线 8 段、4 个 Gate；状态与证据落库，任务中断可从 checkpoint 恢复 |
| 1:30–2:40 | 任务详情 Gate 面板 | 依次点 G1→G4 的「通过」，每步停留 3 秒看状态与产物变化 | 人工只在 Gate 放行，不填价格和文案；重复提交会被 waiting 校验/任务锁拒绝（409），不会推进；G1 选题、G2 方案/成本、G3 素材、G4 合规终审 |
| 2:40–3:30 | `/selection` 选品采集池 | 切站点分类（泰国 101 = 81 Priceza + 20 知虾 Shopee / 中国 24），点一张候选卡看向评分与证据 | 候选来自真实抓取快照（Priceza / 苏宁），带来源与时间；三关合格判定 |
| 3:30–4:30 | `/amazon` Amazon 上架包 | 点「A/B 生成」，等约 5 秒，指两版标题差异与合规/关键词覆盖 | 接真实模型（DeepSeek）生成 A/B 两版；合规、禁词、关键词覆盖一起算；可导出上架包 |
| 4:30–5:30 | `/mcp` + 管理台 | 先看工具目录（域 / Scope / 风险级别），切到管理台「Tool 治理」点「立即扫描」，指出 0.9238 那条建议，点「标记忽略」 | MCP 四层治理：域隔离 → Token 权限 → `search_tools` 检索 → 离线去重；只产建议不自动合并，人工决定 |
| 5:30–6:15 | 终端 | 跑三条命令：`/health` 轮询看 `X-Upstream` 交替、MCP 会话跨实例 404、CLI 跑一次 `smoke_api.py` 尾行 | 业务侧双实例 + 网关轮询；MCP 侧会话粘滞，所以跨实例会 404；CI 里有单测与冒烟 |
| 6:15–6:30 | 文档目录 | 打开 `docs/13_系统架构说明.md` 扫一眼 | 架构说明与 AI 参与/人工检查都在这份两页文档里；README 有完整操作步骤与环境变量 |

## 终端命令（可直接复制）

```powershell
# 1) 业务网关轮询：多次请求看 X-Upstream 在两台间切换
1..6 | % { curl.exe -s -D - -o NUL http://127.0.0.1:8020/health | Select-String "X-Upstream" }

# 2) MCP 会话不跨实例（用上一段 initialize 拿到的 session 打另一台会 404，见 docs/12）

# 3) 冒烟（约 60 项接口检查）
cd D:\workspace\yf-listing-agent
py -3.11 scripts\smoke_api.py --skip-mcp
```

## 录制要点

1. **每段都要有一次真实点击 + 页面变化**，不要只念稿；
2. 生成类操作（A/B 生成、治理扫描）**不要剪掉等待**，让面试官看到它是真的在跑；
3. 失败也不怕：如果哪一步报错，正好讲你的降级设计（Mock 回退、Redis 不可用、检索三层回退）；
4. 结尾不要停在「谢谢观看」，停在「文档在哪、怎么跑」，方便对方复现。

## 常见卡点

| 现象 | 处理 |
|---|---|
| A/B 生成报「未启用 live 模型」 | 根目录 `.env` 缺 `YF_MODEL_MODE=live` / Key；改完 `docker compose up -d backend` |
| 任务列表为空 | 数据库被 `down -v` 清空；`docker compose up -d` 会重新建表并 seed |
| 管理台打不开 | 等 30 秒（Spring Boot 启动慢）；或看 `docker compose logs mcp-platform` |
| Tool 治理页 0 条建议 | 点「立即扫描」；演示数据里已预置 `product_search_v2`，应命中 1 对 |

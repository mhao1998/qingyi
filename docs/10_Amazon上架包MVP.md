# Amazon 单品上架包（最小闭环）

> 目标：把「选品之后」的 Listing、合规、评论、广告动作做成一个每天能跑的工具，
> 对应 Amazon 跨境 AI 工程师 JD 的第 1、3、4、5 条。
> 当前是**模板生成 + 规则校验**，输入可以替换成 SP-API / 领星 / 积加导出。

## 1. 闭环

```text
输入（商品名 / 卖点 / 规格 / 关键词 / 评论 CSV / 广告 CSV / 库存 CSV）
  → Listing：标题、五点、描述、Search Terms、A+ 大纲
  → 合规：禁词、绝对化、字符、五点数量、Search Terms 字节、规格一致性
  → 关键词覆盖：哪些词进了标题/五点/描述/Search Terms
  → 评论归因：差评率、痛点分布、改进动作
  → 广告诊断：CTR / CVR / ACOS / ROAS / CPA + 动作
  → 库存补货：覆盖天数、补货点、建议补货量、断货日期
  → 评测：关键词覆盖、Listing 结构、合规、Token 成本
  → 人工审核 → 落库 → 导出 JSON / Markdown 上架包
```

## 2. 入口

- 页面：`http://localhost:5173/amazon`
- 页面顶部用三个视图切换：**① 上架包 / ② 库存补货 / ③ 审核历史**，不依赖向下滚动发现功能
- API：`POST /api/amazon/build`
- CSV 导入：`POST /api/amazon/import/reviews`、`/ads`、`/inventory`（body 为 CSV 文本）
- 大模型 A/B：`POST /api/amazon/build/ab`；模型状态：`GET /api/amazon/llm/status`
- 图片合规：`POST /api/amazon/image/check`（body 为图片二进制）
- 运行记录：`GET /api/amazon/runs`、`GET /api/amazon/runs/{id}`、`POST /api/amazon/runs/{id}/review`
- 示例输入：`GET /api/amazon/sample`
- 命令行演示：`cd backend && py -3.11 scripts/amazon_demo.py`
- 产物：`data/reports/amazon_package_YYYYMMDD.json/.md`

CSV 支持中英文表头：

| 类型 | 必需列 | 可选列 |
|---|---|---|
| 评论 | `rating` / `星级`、`body` / `内容` | `title` / `标题` |
| 广告 | `impressions` / `曝光`、`clicks` / `点击` | `orders`、`spend`、`sales` |
| 库存 | `sku`、`on_hand` / `可售库存`、`units_sold_30d` / `30天销量`、`lead_time_days` / `备货天数` | `inbound`、`safety_days`、`moq`、`pack_size` |

广告 CSV 多行（按 campaign / 日期）会自动求和；评论超过 500 条只保留前 500 条并给出 warning。
库存按「日均销量 → 覆盖天数 → 补货点 → 建议补货量（箱规向上取整、不低于 MOQ）」计算，并给出断货风险/健康/库存偏高。

## 3. 输入字段

| 字段 | 说明 |
|---|---|
| `product_name` | 商品名，必填 |
| `brand` / `category` | 品牌、类目 |
| `target_price` | 目标售价 USD |
| `target_user` / `usage_scenarios` | 目标人群、使用场景 |
| `selling_points` | 5 条卖点，建议 `标签: 说明` |
| `specs` | 规格键值对；文案里的数字必须能在这里找到 |
| `keywords` | 关键词列表，用于覆盖率与 Search Terms |
| `competitor_titles` | 竞品标题（当前只记录，未做竞品拆解） |
| `reviews` | `[{rating, title, body}]` |
| `ads` | `impressions/clicks/orders/spend/sales` |

## 4. 规则与阈值

- 标题 ≤ 200 字符；>150 给 WARNING。
- 五点必须 5 条。
- Search Terms ≤ 250 字节。
- 禁词：`best`、`#1`、`100%`、`free`、`waterproof`、`cure`、`fda`、`guaranteed` 等 → ERROR。
- 文案里的 `数字+单位` 必须出现在 `specs` 中，否则 WARNING。
- 广告动作：
  - ACOS > 30% → 否词/降 bid
  - CTR < 0.4% → 换主图/标题
  - CVR < 8% → 检查价格/评论/A+/五点
  - ROAS < 3 → 收缩预算
- 评论痛点：结构/质量、尺寸、气味、安装、密封、包装、物流。

## 5. 大模型 A/B

- 在 `backend/.env` 配 DeepSeek（模板见 `.env.example`，`.env` 已 gitignore）。
- `POST /api/amazon/build/ab` 同一商品生成两版：
  - **A 版**：关键词覆盖优先，尽量自然融入关键词。
  - **B 版**：转化优先，先打差评痛点，不为覆盖牺牲可读性。
- 两版各自跑合规、关键词覆盖、Token 统计，返回推荐版和对比表。
- 实测（示例商品）：A 合规 WARN / 覆盖 100% / 1006 tokens；B 合规 WARN / 覆盖 70% / 1022 tokens；推荐 A。
- 护栏迭代：发现 `free up space` 被禁词 `free` 误伤，已改成只拦 `free shipping`、`free gift` 等短语，并新增单测。

## 6. 图片合规

- 页面「图片合规」tab 上传主图，`POST /api/amazon/image/check` 返回检查结果。
- 图片素材库：
  - 本地上传：`POST /api/amazon/image/import`
  - URL 导入（淘宝/抖音/1688）：`POST /api/amazon/image/import-url`
  - 列表/文件/改授权：`GET /api/amazon/images`、`GET /api/amazon/images/{id}/file`、`POST /api/amazon/images/{id}/license`
  - 每张图记录 `source_url`、`source_site`、`license_status`、`sha256`、合规状态。
  - Demo 模式下图片默认可加入上架包，不做授权拦截；`license_status` 只保留字段，方便以后接正式审核。
- 自动检查：
  - 最短边 ≥1000px（<500 FAIL，500-1000 WARN）
  - 主图比例 1:1
  - 纯白背景 ≥90%（边缘采样）
  - 主体占比 50%-95%
  - JPG/PNG/WebP、透明通道
- 文字 / Logo / 水印标记为 **MANUAL**，需要人工确认或接视觉模型，不假装自动通过。
- 实测：1200×1200 白底红块 → PASS；灰底 → FAIL；500×500 → WARN。

## 7. JD 对应

| JD 要求 | 本项目 |
|---|---|
| Listing 标题/五点/A+ 文案 | ✅ 模板 + 大模型 A/B 两版 |
| 关键词挖掘 | 🟡 输入关键词 + 覆盖率；未做自动拓词 |
| 合规校验 | ✅ 禁词/字符/规格一致性 |
| 差评情感分析 | ✅ 规则归因 + 痛点分布 |
| 买家消息回复 | ⬜ 未做 |
| 广告调价 | 🟡 诊断 + 动作建议，未接广告 API |
| 库存补货 | ✅ 覆盖天数 / 补货点 / 建议补货 / 断货日期 |
| 买家消息回复 | ⬜ 未做 |
| SP-API / ERP 数据管道 | 🟡 评论/广告/库存 CSV 导入已完成；真实 API 未接 |
| 运行记录 / 审核留痕 | ✅ `amazon_run` 落库 + 审核接口，可回看 |
| RAG 知识库 | ✅ 10 条政策/SOP，BM25 检索 + 出处 |
| 输出护栏/评测 | ✅ 规则护栏 + A/B 对比 + 关键词/合规/Token 指标 |
| 大模型 A/B | ✅ DeepSeek 两版生成 + 推荐 |
| 多模态图片合规 | 🟡 尺寸/白底/主体占比/格式自动查；文字/Logo 人工确认 |
| 素材来源/授权 | ✅ 淘宝/抖音/1688 URL 或本地上传，记录来源与哈希；demo 不拦截 |

## 8. 下一步

1. ✅ **CSV 导入**：评论、广告、库存报表上传，自动解析/汇总；支持中英文表头。
2. ✅ **接大模型**：DeepSeek 生成 A/B 两版，保留规则护栏。
3. ✅ **RAG**：10 条政策/SOP，生成时引用出处。
4. ✅ **持久化**：每次 run 落 `amazon_run`，支持历史回看和人工审核留痕。
5. ✅ **图片合规 + 素材库（基础版）**：尺寸、比例、白底、主体占比、格式；来源登记；视觉检测待接。
6. **广告/库存 API**：接广告报表与库存周转，替代 CSV。

## 9. 边界

- **单版生成仍是模板**；A/B 走大模型。A/B 也不等于终稿，定位是「可审核的初稿」。
- 图片合规是**像素启发式**，不能替代亚马逊人工审核；文字/Logo/水印必须人工确认。
- 图片 URL 导入只允许公网 http/https；淘宝/抖音图片的版权由使用者负责。demo 不做授权拦截，商用前需自行确认。
- 示例数据是合成的，但字段结构与 ERP/SP-API 导出一致，可直接替换。
- 没有真实 Amazon 发布 API；导出包用于人工粘贴/上架。
- 模型 Key 只在 `backend/.env`，不写进代码、不提交。

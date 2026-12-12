# 静态原型（已冻结）

> 主前端已迁到 `frontend/`（React + TypeScript + Ant Design，端口 5173）。
> 本目录只保留为**设计参考**和**零构建演示**，不再新增功能。

## 现状

- 设计源：`styles.css` 已移植到 `frontend/src/design.css`，AntD 对齐在 `frontend/src/design-overrides.css`
- 页面：`index.html`（选品）、`content.html`、`materials.html`、`qualification.html`、`rules.html`、`agents.html`
- 数据：`mock.js` + `api.js`，全部在前端模拟，不请求 FastAPI
- 启动：`python gateway.py` → http://localhost:5180/materials.html

## 为什么保留

1. 设计对照：React 版的视觉基线，改样式时能并排看。
2. 零构建兜底：Node/依赖坏掉时，仍能用一个 Python 进程演示完整流程。
3. 作品集叙事：可以讲「静态原型 → React 实现」的演进，而不是只有最终版。

## 边界

- 不在这里修 bug 或加功能；所有新改动进 `frontend/`。
- 如果后续确认不再需要设计对照，可整体移到 `legacy/` 或删除（先备份 `styles.css`）。

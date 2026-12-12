---
title: "QingYi 指标口径：任务"
type: text-to-sql-metrics
system: qingyi
businessDomain: "任务"
resourceUri: "bear://qingyi/text-to-sql/metrics/homework"
---

# QingYi 指标口径：任务

## 业务域说明

项目组任务、任务提交、逾期提交、顾问批注和成绩。

## 指标口径

| 指标 | 业务含义 | 计算口径 | 主表 | 时间字段 | 可用维度 |
| --- | --- | --- | --- | --- | --- |
| 任务数 | 发布的任务数量。 | `COUNT(homework.id)` | `homework` | `homework_date` 或 `created_at` | 项目组、项目内容、日期 |
| 任务提交数 | 用户提交记录数量。 | `COUNT(homework_submission.id)` | `homework_submission` | `submit_time` | 任务、项目组、用户、日期 |
| 提交用户数 | 有提交记录的去重用户数。 | `COUNT(DISTINCT homework_submission.student_id)` | `homework_submission` | `submit_time` | 任务、项目组、日期 |
| 任务提交率 | 提交用户数占项目组用户数的比例。 | `COUNT(DISTINCT homework_submission.student_id) / COUNT(student.id)`，分母通常为同项目组用户数 | `homework_submission`, `student` | `submit_time` 或 `homework.deadline` | 任务、项目组、日期 |
| 逾期提交数 | 逾期提交记录数量。 | `COUNT(homework_submission.id)` where `homework_submission.late_submitted = 1` | `homework_submission` | `submit_time` | 任务、项目组、用户、日期 |
| 逾期率 | 逾期提交数占提交数的比例。 | `COUNT(submission where late_submitted=1) / COUNT(submission)` | `homework_submission` | `submit_time` | 任务、项目组、日期 |
| 平均成绩 | 任务提交记录的平均分。 | `AVG(homework_submission.score)` | `homework_submission` | `submit_time` | 任务、项目组、用户、日期 |
| 最高成绩 | 任务提交记录最高分。 | `MAX(homework_submission.score)` | `homework_submission` | `submit_time` | 任务、项目组、日期 |
| 最低成绩 | 任务提交记录最低分。 | `MIN(homework_submission.score)` | `homework_submission` | `submit_time` | 任务、项目组、日期 |

## 口径说明

- 任务提交率的分母需要明确：全班用户、启用用户、或某产品用户。默认建议使用同项目组用户数；如要排除停用用户，应加入 `student.status = 'ACTIVE'`。
- 成绩统计应排除 `score IS NULL` 的未批改记录。

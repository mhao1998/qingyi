---
title: "QingYi 指标口径：提升计划"
type: text-to-sql-metrics
system: qingyi
businessDomain: "提升计划"
resourceUri: "bear://qingyi/text-to-sql/metrics/growth"
---

# QingYi 指标口径：提升计划

## 业务域说明

线上提升计划、提升日历、每日提升进度和视频进度。

## 指标口径

| 指标 | 业务含义 | 计算口径 | 主表 | 时间字段 | 可用维度 |
| --- | --- | --- | --- | --- | --- |
| 提升计划数 | 提升计划记录数量。 | `COUNT(student_growth_plan.id)` | `student_growth_plan` | `created_at` 或 `start_date` | 状态、项目、用户、日期 |
| 生效提升计划数 | 状态为生效的提升计划数量。 | `COUNT(student_growth_plan.id)` where `student_growth_plan.status = 'ACTIVE'` | `student_growth_plan` | `start_date` | 项目、用户、日期 |
| 取消提升计划数 | 状态为取消的提升计划数量。 | `COUNT(student_growth_plan.id)` where `student_growth_plan.status = 'CANCELED'` | `student_growth_plan` | `created_at` 或 `start_date` | 项目、用户、日期 |
| 计划提升天数 | 提升日历记录数量。 | `COUNT(student_growth_calendar.id)` | `student_growth_calendar` | `growth_date` | 计划、用户、项目、阶段、日期 |
| 已完成提升天数 | 状态为已完成的提升日历数量。 | `COUNT(student_growth_calendar.id)` where `student_growth_calendar.status = 'DONE'` | `student_growth_calendar` | `growth_date` | 计划、用户、项目、阶段、日期 |
| 提升完成率 | 已完成提升天数占计划提升天数的比例。 | `COUNT(calendar where status='DONE') / COUNT(calendar)` | `student_growth_calendar` | `growth_date` | 计划、用户、项目、阶段、日期 |
| 视频观看人数 | 有视频观看进度记录的去重用户数。 | `COUNT(DISTINCT student_video_progress.student_id)` | `student_video_progress` | `last_watch_time` | 视频、用户、日期 |
| 视频完成人数 | 视频完成标记为 Y 的去重用户数。 | `COUNT(DISTINCT student_video_progress.student_id)` where `student_video_progress.completed = 'Y'` | `student_video_progress` | `last_watch_time` | 视频、用户、日期 |
| 视频平均进度 | 视频观看进度百分比平均值。 | `AVG(student_video_progress.progress_percent)` | `student_video_progress` | `last_watch_time` | 视频、用户、日期 |
| SOP 分配数 | 已分配 SOP 记录数量。 | `COUNT(student_sop.id)` where `student_sop.status = 'ASSIGNED'` | `student_sop` | `sop_time` | 导师、用户、日期 |

## 口径说明

- 提升计划状态只表示计划是否生效，不代表计划完成；完成情况应使用 `student_growth_calendar.status`。
- 视频完成率可按人数、记录数或视频数统计；本资源默认按去重用户数。

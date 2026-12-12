---
title: "QingYi 业务术语：提升计划"
type: text-to-sql-business-terms
system: qingyi
businessDomain: "提升计划"
resourceUri: "bear://qingyi/text-to-sql/business/growth"
---

# QingYi 业务术语：提升计划

## 业务域说明

线上提升计划、提升日历、每日提升进度和视频进度。

## 核心业务术语

| 术语 | 含义 | 主要表字段 |
| --- | --- | --- |
| 提升计划 | 线上用户的项目提升计划，关联用户、项目和 SOP。 | `student_growth_plan.id`, `student_growth_plan.student_id`, `student_growth_plan.course_id`, `student_growth_plan.sop_id`, `student_growth_plan.start_date`, `student_growth_plan.status` |
| 生效提升计划 | 状态为生效的提升计划。 | `student_growth_plan.status = 'ACTIVE'` |
| 取消提升计划 | 状态为取消的提升计划。 | `student_growth_plan.status = 'CANCELED'` |
| 提升日历 | 提升计划拆解到每天的提升安排，记录提升日期、阶段名称、第几天和完成状态。 | `student_growth_calendar.plan_id`, `student_growth_calendar.growth_date`, `student_growth_calendar.stage_name`, `student_growth_calendar.day_index`, `student_growth_calendar.status` |
| 待提升日 | 提升日历中状态为待提升的日期。 | `student_growth_calendar.status = 'TODO'` |
| 已完成提升日 | 提升日历中状态为已完成的日期。 | `student_growth_calendar.status = 'DONE'` |
| 阶段名称 | 提升日历中的项目阶段名称。 | `student_growth_calendar.stage_name` |
| 视频观看进度 | 用户观看项目视频的进度记录，包含已观看秒数、视频总时长、进度百分比和完成标记。 | `student_video_progress.student_id`, `student_video_progress.video_id`, `student_video_progress.watched_seconds`, `student_video_progress.duration_seconds`, `student_video_progress.progress_percent`, `student_video_progress.completed` |
| 视频完成 | 视频进度记录中完成标记为 Y。 | `student_video_progress.completed = 'Y'` |
| 用户 SOP | 用户加入 SOP 或导师服务记录。 | `student_sop.student_id`, `student_sop.mentor_id`, `student_sop.sop_time`, `student_sop.status` |

## 常用状态值

| 对象 | 字段 | 值 | 含义 |
| --- | --- | --- | --- |
| 提升计划 | `student_growth_plan.status` | `ACTIVE` | 生效 |
| 提升计划 | `student_growth_plan.status` | `CANCELED` | 取消 |
| 提升日历 | `student_growth_calendar.status` | `TODO` | 待提升 |
| 提升日历 | `student_growth_calendar.status` | `DONE` | 已完成 |
| 视频进度 | `student_video_progress.completed` | `Y` | 已完成 |
| 视频进度 | `student_video_progress.completed` | `N` | 未完成 |
| 用户 SOP | `student_sop.status` | `ASSIGNED` | 已分配 |
| 用户 SOP | `student_sop.status` | `CANCELED` | 已取消 |

## 常用关联

| 关系 | 连接字段 |
| --- | --- |
| 提升计划关联用户 | `student_growth_plan.student_id = student.id` |
| 提升计划关联项目 | `student_growth_plan.course_id = sys_course.id` |
| 提升计划关联 SOP | `student_growth_plan.sop_id = student_sop.id` |
| 提升日历关联提升计划 | `student_growth_calendar.plan_id = student_growth_plan.id` |
| 提升日历关联用户 | `student_growth_calendar.student_id = student.id` |
| 视频进度关联用户 | `student_video_progress.student_id = student.id` |
| 视频进度关联项目视频 | `student_video_progress.video_id = course_video.id` |

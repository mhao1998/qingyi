---
title: "QingYi 指标口径：业务教务"
type: text-to-sql-metrics
system: qingyi
businessDomain: "业务教务"
resourceUri: "bear://qingyi/text-to-sql/metrics/service"
---

# QingYi 指标口径：业务教务

## 业务域说明

项目、项目阶段、项目组、机构、日程和值班安排。

## 指标口径

| 指标 | 业务含义 | 计算口径 | 主表 | 时间字段 | 可用维度 |
| --- | --- | --- | --- | --- | --- |
| 项目数 | 项目基础信息数量。 | `COUNT(sys_course.id)` | `sys_course` | `created_at` | 服务方式、项目名称 |
| 项目组数 | 项目组数量。 | `COUNT(sys_class.id)` | `sys_class` | `created_at` | 项目、机构、负责人、期数 |
| 机构项目组数 | 每个机构下的项目组数量。 | `COUNT(sys_class.id)` group by `sys_class.campus_id` | `sys_class` | `created_at` | 机构、项目 |
| 项目阶段数 | 项目详情或阶段数量。 | `COUNT(sys_course_detail.id)` | `sys_course_detail` | `created_at` | 项目、阶段 |
| 排期次数 | 项目组日程记录数量。 | `COUNT(sys_class_schedule.id)` | `sys_class_schedule` | `schedule_date` | 项目组、项目、顾问、服务类型、日期 |
| 常规服务次数 | 服务类型为常规服务的日程数量。 | `COUNT(sys_class_schedule.id)` where `sys_class_schedule.class_type = 'CLASS'` | `sys_class_schedule` | `schedule_date` | 项目组、项目、顾问、日期 |
| 自习次数 | 服务类型为自习的日程数量。 | `COUNT(sys_class_schedule.id)` where `sys_class_schedule.class_type = 'SELF_STUDY'` | `sys_class_schedule` | `schedule_date` | 项目组、项目、顾问、日期 |
| 放假次数 | 服务类型为放假的日程数量。 | `COUNT(sys_class_schedule.id)` where `sys_class_schedule.class_type = 'HOLIDAY'` | `sys_class_schedule` | `schedule_date` | 项目组、项目、日期 |
| 顾问排期次数 | 每位顾问的日程记录数量。 | `COUNT(sys_class_schedule.id)` group by `sys_class_schedule.teacher_id` | `sys_class_schedule` | `schedule_date` | 顾问、项目组、项目、服务类型 |

## 口径说明

- 项目组创建时间、日程服务日期和值班日期是不同时间口径；查询业务发生量优先使用 `sys_class_schedule.schedule_date`。
- “时长”如果需要按时长计算，当前字段未提供明确时长长度，应补充业务口径后再计算。

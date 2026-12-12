---
title: "QingYi 表结构：student_growth_calendar"
type: text-to-sql-schema
system: qingyi
table: "student_growth_calendar"
primaryKey: "id"
businessDomain: "提升计划"
resourceUri: "bear://qingyi/text-to-sql/schema/student_growth_calendar"
---

# QingYi 表结构：student_growth_calendar

## 表说明

线上用户每日提升日历，记录提升日期、阶段、计划天数和完成状态。

## 字段

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `bigint` | 提升日历ID |
| `plan_id` | `bigint` | 提升计划ID |
| `student_id` | `bigint` | 用户ID |
| `growth_date` | `date` | 提升日期 |
| `stage_name` | `varchar(128)` | 阶段名称 |
| `day_index` | `int` | 计划总第几天 |
| `stage_day_index` | `int` | 阶段第几天 |
| `status` | `varchar(20)` | 状态：TODO待提升，DONE已完成 |
| `created_at` | `datetime` | 创建时间 |
| `updated_at` | `datetime` | 更新时间 |

## 关联关系

| 目标表 | 本表字段 | 目标字段 | 说明 |
| --- | --- | --- | --- |
| `student_growth_plan` | `plan_id` | `id` | 关联提升计划 |
| `student` | `student_id` | `id` | 关联用户 |

## 字段安全

- 禁止查询字段：无
- 脱敏字段：
  - `stage_name`：`NAME`

## 索引

| 索引名 | 字段 | 唯一 |
| --- | --- | --- |
| `uk_growth_calendar_plan_date` | `plan_id`, `growth_date` | 是 |
| `idx_growth_calendar_student` | `student_id` | 否 |
| `idx_growth_calendar_plan` | `plan_id` | 否 |

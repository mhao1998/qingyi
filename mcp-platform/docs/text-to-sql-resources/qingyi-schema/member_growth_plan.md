---
title: "QingYi 表结构：student_growth_plan"
type: text-to-sql-schema
system: qingyi
table: "student_growth_plan"
primaryKey: "id"
businessDomain: "提升计划"
resourceUri: "bear://qingyi/text-to-sql/schema/student_growth_plan"
---

# QingYi 表结构：student_growth_plan

## 表说明

线上用户提升计划，关联用户、项目、加入 SOP 和计划状态。

## 字段

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `bigint` | 线上提升计划ID |
| `student_id` | `bigint` | 用户ID |
| `course_id` | `bigint` | 项目ID |
| `sop_id` | `bigint` | SOP记录ID |
| `start_date` | `date` | 开始提升日期 |
| `status` | `varchar(20)` | 状态：ACTIVE生效，CANCELED取消 |
| `created_at` | `datetime` | 创建时间 |
| `updated_at` | `datetime` | 更新时间 |

## 关联关系

| 目标表 | 本表字段 | 目标字段 | 说明 |
| --- | --- | --- | --- |
| `student` | `student_id` | `id` | 关联用户 |
| `sys_course` | `course_id` | `id` | 关联项目 |
| `student_sop` | `sop_id` | `id` | 关联加入 SOP |
| `student_growth_calendar` | `id` | `plan_id` | 关联提升日历 |

## 索引

| 索引名 | 字段 | 唯一 |
| --- | --- | --- |
| `idx_student_growth_plan_student` | `student_id` | 否 |
| `idx_student_growth_plan_course` | `course_id` | 否 |
| `idx_student_growth_plan_sop` | `sop_id` | 否 |
| `idx_student_growth_plan_status` | `status` | 否 |

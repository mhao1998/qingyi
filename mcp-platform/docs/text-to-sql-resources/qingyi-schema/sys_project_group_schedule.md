---
title: "QingYi 表结构：sys_class_schedule"
type: text-to-sql-schema
system: qingyi
table: "sys_class_schedule"
primaryKey: "id"
businessDomain: "项目组业务"
resourceUri: "bear://qingyi/text-to-sql/schema/sys_class_schedule"
---

# QingYi 表结构：sys_class_schedule

## 表说明

项目组每日日程，记录服务日期、顾问、项目内容和项目阶段。

## 字段

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `bigint` | 日程ID |
| `class_id` | `bigint` | 项目组ID |
| `teacher_id` | `bigint` | 顾问ID |
| `schedule_date` | `date` | 服务日期 |
| `course_detail_id` | `bigint` | 项目详情ID |
| `course_content` | `varchar(1000)` | 项目内容 |
| `class_type` | `varchar(32)` | 服务类型：CLASS/SELF_STUDY/HOLIDAY |
| `created_at` | `datetime` | 创建时间 |
| `updated_at` | `datetime` | 更新时间 |

## 关联关系

| 目标表 | 本表字段 | 目标字段 | 说明 |
| --- | --- | --- | --- |
| `sys_class` | `class_id` | `id` | 关联项目组 |
| `sys_course_detail` | `course_detail_id` | `id` | 关联项目详情 |

## 索引

| 索引名 | 字段 | 唯一 |
| --- | --- | --- |
| `uk_class_date` | `class_id`, `schedule_date` | 是 |
| `idx_teacher_id` | `teacher_id` | 否 |
| `idx_course_detail_id` | `course_detail_id` | 否 |

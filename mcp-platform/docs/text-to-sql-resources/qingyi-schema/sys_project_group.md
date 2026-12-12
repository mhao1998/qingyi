---
title: "QingYi 表结构：sys_class"
type: text-to-sql-schema
system: qingyi
table: "sys_class"
primaryKey: "id"
businessDomain: "项目组"
resourceUri: "bear://qingyi/text-to-sql/schema/sys_class"
---

# QingYi 表结构：sys_class

## 表说明

项目组信息，包含项目组期数、负责人、机构和项目。

## 字段

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `bigint` | 项目组ID |
| `class_period` | `varchar(64)` | 项目组期数 |
| `head_teacher_id` | `bigint` | 负责人ID |
| `campus_id` | `bigint` | 机构ID |
| `course_id` | `bigint` | 项目ID |
| `created_at` | `datetime` | 创建时间 |
| `updated_at` | `datetime` | 更新时间 |

## 关联关系

| 目标表 | 本表字段 | 目标字段 | 说明 |
| --- | --- | --- | --- |
| `sys_campus` | `campus_id` | `id` | 关联机构 |
| `sys_course` | `course_id` | `id` | 关联项目 |
| `student` | `id` | `class_id` | 关联项目组用户 |
| `sys_class_schedule` | `id` | `class_id` | 关联日程 |

## 索引

| 索引名 | 字段 | 唯一 |
| --- | --- | --- |
| `idx_head_teacher_id` | `head_teacher_id` | 否 |
| `idx_campus_id` | `campus_id` | 否 |
| `idx_course_id` | `course_id` | 否 |

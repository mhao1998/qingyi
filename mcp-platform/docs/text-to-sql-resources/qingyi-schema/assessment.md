---
title: "QingYi 表结构：exam"
type: text-to-sql-schema
system: qingyi
table: "exam"
primaryKey: "id"
businessDomain: "测评"
resourceUri: "bear://qingyi/text-to-sql/schema/exam"
---

# QingYi 表结构：exam

## 表说明

测评安排，关联测评卷和项目组，记录测评时间、时长、监考人和结果可见状态。

## 字段

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `bigint` | 测评ID |
| `paper_id` | `bigint` | 测评卷ID |
| `class_id` | `bigint` | 项目组ID |
| `start_time` | `datetime` | 可进入测评开始时间 |
| `end_time` | `datetime` | 可进入测评截止时间 |
| `duration_minutes` | `int` | 用户个人答题时长，单位分钟 |
| `invigilator_user_id` | `mediumtext` | 监考顾问 |
| `answer_visible` | `tinyint(1)` | 是否向用户公布答卷判定结果 |
| `created_at` | `datetime` | 创建时间 |
| `updated_at` | `datetime` | 更新时间 |

## 关联关系

| 目标表 | 本表字段 | 目标字段 | 说明 |
| --- | --- | --- | --- |
| `exam_paper` | `paper_id` | `id` | 关联测评卷 |
| `sys_class` | `class_id` | `id` | 关联项目组 |
| `student_exam_record` | `id` | `exam_id` | 关联用户测评记录 |

## 索引

| 索引名 | 字段 | 唯一 |
| --- | --- | --- |
| `idx_exam_paper` | `paper_id` | 否 |
| `idx_exam_class_time` | `class_id`, `start_time`, `end_time` | 否 |

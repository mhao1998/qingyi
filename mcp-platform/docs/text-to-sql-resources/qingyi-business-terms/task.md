---
title: "QingYi 业务术语：任务"
type: text-to-sql-business-terms
system: qingyi
businessDomain: "任务"
resourceUri: "bear://qingyi/text-to-sql/business/homework"
---

# QingYi 业务术语：任务

## 业务域说明

项目组任务、任务提交、逾期提交、顾问批注和成绩。

## 核心业务术语

| 术语 | 含义 | 主要表字段 |
| --- | --- | --- |
| 任务 | 项目组发布的任务任务，包含标题、内容文件、答案文件、任务日期、开始时间、截止时间和备注。 | `homework.id`, `homework.title`, `homework.class_id`, `homework.homework_date`, `homework.start_time`, `homework.deadline` |
| 任务内容 | 任务题目或内容文件，存储为对象存储 Key 和文件名。 | `homework.content_object_key`, `homework.content_file_name` |
| 任务答案 | 任务答案文件及用户可见状态。 | `homework.answer_object_key`, `homework.answer_file_name`, `homework.answer_student_visible` |
| 任务提交 | 用户对任务的提交记录，包含提交文件、提交时间、逾期标记、顾问批注和分数。 | `homework_submission.homework_id`, `homework_submission.student_id`, `homework_submission.submit_time`, `homework_submission.late_submitted`, `homework_submission.score` |
| 已提交任务 | 存在提交记录的用户任务。 | `homework_submission.id` |
| 逾期提交 | 提交记录中逾期标记为真。 | `homework_submission.late_submitted = 1` |
| 任务成绩 | 顾问批改后的分数。 | `homework_submission.score` |
| 顾问批注 | 顾问对用户提交内容的批注。 | `homework_submission.teacher_remark` |

## 常用状态值

| 对象 | 字段 | 值 | 含义 |
| --- | --- | --- | --- |
| 任务答案 | `homework.answer_student_visible` | `1` | 用户可见 |
| 任务答案 | `homework.answer_student_visible` | `0` | 用户不可见 |
| 任务提交 | `homework_submission.late_submitted` | `1` | 逾期提交 |
| 任务提交 | `homework_submission.late_submitted` | `0` | 非逾期提交 |

## 常用关联

| 关系 | 连接字段 |
| --- | --- |
| 任务关联提交记录 | `homework.id = homework_submission.homework_id` |
| 任务关联项目组 | `homework.class_id = sys_class.id` |
| 提交记录关联用户 | `homework_submission.student_id = student.id` |
| 提交记录关联项目组 | `homework_submission.class_id = sys_class.id` |

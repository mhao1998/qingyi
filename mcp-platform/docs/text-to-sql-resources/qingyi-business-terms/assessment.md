---
title: "QingYi 业务术语：测评"
type: text-to-sql-business-terms
system: qingyi
businessDomain: "测评"
resourceUri: "bear://qingyi/text-to-sql/business/exam"
---

# QingYi 业务术语：测评

## 业务域说明

测评库、测评卷、测评安排、测评记录、答题明细和成绩。

## 核心业务术语

| 术语 | 含义 | 主要表字段 |
| --- | --- | --- |
| 测评库题目 | 测评库中的独立题目，包含题型、题干、正确答案、解析、难度和状态。 | `exam_question.id`, `exam_question.question_type`, `exam_question.question_content`, `exam_question.answer_content`, `exam_question.difficulty`, `exam_question.status` |
| 题目选项 | 客观题的选项信息。 | `exam_question_option.question_id` |
| 题目项目关系 | 题目与项目的归属关系。 | `exam_question_course.question_id`, `exam_question_course.course_id` |
| 测评卷 | 一套测评用卷。 | `exam_paper.id`, `exam_paper.paper_name` |
| 测评卷题目 | 测评卷与题目的关联及题目在测评卷中的分值。 | `exam_paper_question.paper_id`, `exam_paper_question.question_id`, `exam_paper_question.question_score` |
| 测评安排 | 面向项目组发布的测评，包含测评卷、项目组、开始/截止时间、测评时长和监考顾问。 | `exam.id`, `exam.paper_id`, `exam.class_id`, `exam.start_time`, `exam.end_time`, `exam.duration_minutes`, `exam.invigilator_user_id` |
| 用户测评记录 | 用户参加某场测评的记录，包含实际开始时间、提交时间、测评状态、批改状态和得分。 | `student_exam_record.exam_id`, `student_exam_record.student_id`, `student_exam_record.status`, `student_exam_record.grading_status`, `student_exam_record.score` |
| 答题明细 | 用户在测评中每道题的作答记录，包含题型、题目分值、答案内容、是否正确和本题得分。 | `student_exam_answer.record_id`, `student_exam_answer.question_id`, `student_exam_answer.correct`, `student_exam_answer.score` |
| 已提交测评 | 用户测评记录状态为已提交。 | `student_exam_record.status = 'SUBMITTED'` |
| 测评超时 | 用户测评记录状态为超时。 | `student_exam_record.status = 'TIMEOUT'` |
| 批改完成 | 用户测评记录批改状态为完成。 | `student_exam_record.grading_status = 'COMPLETED'` |

## 常用状态值

| 对象 | 字段 | 值 | 含义 |
| --- | --- | --- | --- |
| 用户测评记录 | `student_exam_record.status` | `IN_PROGRESS` | 答题中 |
| 用户测评记录 | `student_exam_record.status` | `SUBMITTED` | 已提交 |
| 用户测评记录 | `student_exam_record.status` | `TIMEOUT` | 超时 |
| 用户测评记录 | `student_exam_record.grading_status` | `PENDING` | 待批改 |
| 用户测评记录 | `student_exam_record.grading_status` | `GRADING` | 批改中 |
| 用户测评记录 | `student_exam_record.grading_status` | `COMPLETED` | 批改完成 |
| 答题明细 | `student_exam_answer.correct` | `1` | 正确 |
| 答题明细 | `student_exam_answer.correct` | `0` | 错误 |

## 常用关联

| 关系 | 连接字段 |
| --- | --- |
| 测评关联测评卷 | `exam.paper_id = exam_paper.id` |
| 测评关联项目组 | `exam.class_id = sys_class.id` |
| 测评记录关联测评 | `student_exam_record.exam_id = exam.id` |
| 测评记录关联用户 | `student_exam_record.student_id = student.id` |
| 答题明细关联测评记录 | `student_exam_answer.record_id = student_exam_record.id` |
| 答题明细关联测评 | `student_exam_answer.exam_id = exam.id` |
| 答题明细关联测评卷 | `student_exam_answer.paper_id = exam_paper.id` |
| 答题明细关联题目 | `student_exam_answer.question_id = exam_question.id` |
| 测评卷关联题目 | `exam_paper_question.paper_id = exam_paper.id` and `exam_paper_question.question_id = exam_question.id` |

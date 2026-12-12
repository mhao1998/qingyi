---
title: "QingYi Text-to-SQL 表结构资源目录"
type: text-to-sql-schema-index
system: qingyi
resourceUri: "bear://qingyi/text-to-sql/schema"
---

# QingYi Text-to-SQL 表结构资源目录

本目录由 QingYi 现有 Text-to-SQL 元数据生成，用于审核后上传到 Bear MCP Resource。

## 上传建议

- 总目录 Resource URI：`bear://qingyi/text-to-sql/schema`
- 单表 Resource URI：`bear://qingyi/text-to-sql/schema/{tableName}`
- Resource 内容类型：Markdown
- 使用场景：Agent 生成 SQL 前读取表结构、字段含义、关联关系和字段安全标记。

## 表清单

### AI配置

- [`prompt_template`](./prompt_template.md)：AI 提示词模板，维护提示词编码、名称、当前生效版本和状态。
- [`prompt_template_version`](./prompt_template_version.md)：提示词模板历史版本，记录版本号、内容、备注和状态。

### AI问答

- [`ai_chat_message`](./ai_chat_message.md)：AI 问答消息，记录用户或助手角色、消息内容、模型和 Token 消耗。
- [`ai_chat_session`](./ai_chat_session.md)：用户 AI 问答会话，记录会话标题、状态和压缩后的历史摘要。

### 产品订单

- [`order_product`](./order_product.md)：可售项目产品及价格信息。

### 任务

- [`course_homework_template`](./course_homework_template.md)：项目任务标准或训练集，按项目、服务方式、阶段或天数定义。
- [`homework`](./homework.md)：项目组任务，记录任务日期、内容文件、答案文件、开始和截止时间。
- [`homework_submission`](./homework_submission.md)：用户任务提交记录，包含提交时间、是否逾期、顾问批注和成绩。

### 提升计划

- [`student_growth_calendar`](./student_growth_calendar.md)：线上用户每日提升日历，记录提升日期、阶段、计划天数和完成状态。
- [`student_growth_plan`](./student_growth_plan.md)：线上用户提升计划，关联用户、项目、加入 SOP 和计划状态。

### 用户

- [`student`](./student.md)：用户基础档案，包含用户编号、姓名、手机号、来源、方向、项目组和状态。

### 用户产品

- [`student_product`](./student_product.md)：用户已购产品关系，记录来源支付订单和产品开通状态。

### 用户回访

- [`student_followup_record`](./student_followup_record.md)：用户回访记录，包含回访标签、应回访日期、回访内容、回访人和状态。
- [`student_followup_tag`](./student_followup_tag.md)：用户回访标签配置，定义各标签对应的回访间隔和启用状态。

### 用户服务

- [`student_sop`](./student_sop.md)：用户加入 SOP 记录，包含导师、SOP 时间、视频和完成状态。

### 未标注

- [`course_video`](./course_video.md)：项目视频表
- [`dorm_assignment`](./dorm_assignment.md)：宿舍入住记录表
- [`dorm_bed`](./dorm_bed.md)：宿舍床位表
- [`dorm_building`](./dorm_building.md)：宿舍楼栋表
- [`dorm_room`](./dorm_room.md)：宿舍房间表
- [`student_dorm`](./student_dorm.md)：用户宿舍分配表
- [`student_dorm_bill`](./student_dorm_bill.md)：用户宿舍缴费账单表
- [`student_video_progress`](./student_video_progress.md)：用户视频观看进度表
- [`sys_config`](./sys_config.md)：系统配置表
- [`sys_permission`](./sys_permission.md)：权限表
- [`sys_role`](./sys_role.md)：角色表
- [`sys_role_permission`](./sys_role_permission.md)：角色权限关联表
- [`sys_user`](./sys_user.md)：用户表
- [`sys_user_role`](./sys_user_role.md)：用户角色关联表

### 机构

- [`sys_campus`](./sys_campus.md)：机构基础信息，包含机构地点和负责人。

### 项目组

- [`sys_class`](./sys_class.md)：项目组信息，包含项目组期数、负责人、机构和项目。

### 项目组业务

- [`sys_class_duty`](./sys_class_duty.md)：项目组或机构值班安排，记录顾问、日期、时间段和值班类型。
- [`sys_class_schedule`](./sys_class_schedule.md)：项目组每日日程，记录服务日期、顾问、项目内容和项目阶段。

### 知识库

- [`knowledge_base`](./knowledge_base.md)：知识库基础信息，包含名称、描述和启用状态。
- [`knowledge_document`](./knowledge_document.md)：知识库文档，记录对象存储文件、版本、向量入库状态和切片数量。

### 测评

- [`exam`](./exam.md)：测评安排，关联测评卷和项目组，记录测评时间、时长、监考人和结果可见状态。
- [`exam_paper`](./exam_paper.md)：测评卷信息，包含测评卷名称、所属项目、阶段和总分。
- [`exam_paper_question`](./exam_paper_question.md)：测评卷与题目的关联关系，记录题目在测评卷中的分值。
- [`student_exam_answer`](./student_exam_answer.md)：用户单题答题记录，包含题目、答案内容、对错和得分。
- [`student_exam_record`](./student_exam_record.md)：用户参加测评的记录，包含开始、截止、提交时间、状态、评分状态和总分。

### 测评测评库

- [`exam_question`](./exam_question.md)：测评库题目，记录题型、题干、答案、难度和启用状态。
- [`exam_question_course`](./exam_question_course.md)：题目与项目阶段的关联关系。
- [`exam_question_option`](./exam_question_option.md)：选择题选项，记录选项标识和选项内容。

### 订单支付

- [`order_payment`](./order_payment.md)：支付订单流水，记录支付金额、支付状态、支付成功时间和退款申请金额。
- [`prepay_order`](./prepay_order.md)：预支付订单，记录用户购买产品、原价、优惠和待支付或已支付状态。

### 订单退款

- [`order_refund`](./order_refund.md)：退款订单流水，记录退款金额、退款状态、退款原因和退款成功时间。

### 项目

- [`sys_course`](./sys_course.md)：项目基础信息，包含项目名称、天数和服务方式。
- [`sys_course_detail`](./sys_course_detail.md)：项目阶段或每日项目内容，记录阶段名称、天数和服务内容。

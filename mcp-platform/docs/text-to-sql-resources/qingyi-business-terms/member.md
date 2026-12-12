---
title: "QingYi 业务术语：用户管理"
type: text-to-sql-business-terms
system: qingyi
businessDomain: "用户管理"
resourceUri: "bear://qingyi/text-to-sql/business/student"
---

# QingYi 业务术语：用户管理

## 业务域说明

用户档案、用户状态、项目组归属、用户产品、用户服务和回访。

## 核心业务术语

| 术语 | 含义 | 主要表字段 |
| --- | --- | --- |
| 用户 / 用户 | 用户基础档案对象，包含用户编号、姓名、来源、方向、服务方式、项目组和状态。 | `student.id`, `student.student_no`, `student.student_name`, `student.school`, `student.major`, `student.service_mode`, `student.class_id`, `student.status` |
| 启用用户 | 状态为启用的用户。 | `student.status = 'ACTIVE'` |
| 停用用户 | 状态为停用的用户。 | `student.status = 'INACTIVE'` |
| 线上用户 | 服务方式为线上的用户。 | `student.service_mode = 'ONLINE'` |
| 线下用户 | 服务方式为线下的用户。 | `student.service_mode = 'OFFLINE'` |
| 项目组归属 | 用户所在项目组。线下项目组通常通过用户表的项目组字段关联。 | `student.class_id`, `sys_class.id` |
| 用户标签 | 用户档案上的业务标签。 | `student.student_tag` |
| 用户已购产品 | 用户购买或开通的项目产品关系。 | `student_product.student_id`, `student_product.product_id`, `student_product.status` |
| 用户服务 SOP | 用户加入或服务流程记录，包含导师、SOP 时间和状态。 | `student_sop.student_id`, `student_sop.mentor_id`, `student_sop.sop_time`, `student_sop.status` |
| 回访标签 | 用户回访分类配置。 | `student_followup_tag.id`, `student_followup_tag.student_tag` |
| 回访记录 | 对用户执行的回访或跟进记录。 | `student_followup_record.student_id`, `student_followup_record.followup_tag_id` |
| 宿舍分配 | 用户住宿、楼栋、房间、床位等分配关系。 | `student_dorm`, `dorm_assignment`, `dorm_building`, `dorm_room`, `dorm_bed` |

## 常用状态值

| 对象 | 字段 | 值 | 含义 |
| --- | --- | --- | --- |
| 用户 | `student.status` | `ACTIVE` | 启用 |
| 用户 | `student.status` | `INACTIVE` | 停用 |
| 用户 | `student.service_mode` | `ONLINE` | 线上 |
| 用户 | `student.service_mode` | `OFFLINE` | 线下 |
| 用户产品 | `student_product.status` | `ACTIVE` | 启用 |
| 用户产品 | `student_product.status` | `INACTIVE` | 停用 |
| 用户 SOP | `student_sop.status` | `ASSIGNED` | 已分配 |
| 用户 SOP | `student_sop.status` | `CANCELED` | 已取消 |

## 常用关联

| 关系 | 连接字段 |
| --- | --- |
| 用户关联项目组 | `student.class_id = sys_class.id` |
| 用户关联已购产品 | `student.id = student_product.student_id` |
| 用户已购产品关联产品 | `student_product.product_id = order_product.id` |
| 用户已购产品关联来源支付订单 | `student_product.source_order_no = order_payment.order_no` |
| 用户关联测评记录 | `student.id = student_exam_record.student_id` |
| 用户关联任务提交 | `student.id = homework_submission.student_id` |
| 用户关联提升计划 | `student.id = student_growth_plan.student_id` |
| 用户关联提升日历 | `student.id = student_growth_calendar.student_id` |
| 用户关联视频进度 | `student.id = student_video_progress.student_id` |
| 用户关联 SOP | `student.id = student_sop.student_id` |

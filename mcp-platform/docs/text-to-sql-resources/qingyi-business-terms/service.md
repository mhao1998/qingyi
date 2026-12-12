---
title: "QingYi 业务术语：业务教务"
type: text-to-sql-business-terms
system: qingyi
businessDomain: "业务教务"
resourceUri: "bear://qingyi/text-to-sql/business/service"
---

# QingYi 业务术语：业务教务

## 业务域说明

项目、项目阶段、项目组、机构、日程和值班安排。

## 核心业务术语

| 术语 | 含义 | 主要表字段 |
| --- | --- | --- |
| 项目 | 项目基础信息，包含项目名称、项目天数、服务方式和资料路径。 | `sys_course.id`, `sys_course.course_name`, `sys_course.course_days`, `sys_course.service_mode` |
| 项目阶段 / 每日项目内容 | 项目下的阶段或每日业务内容。 | `sys_course_detail.course_id`, `sys_course_detail.stage_name`, `sys_course_detail.day_number`, `sys_course_detail.class_content` |
| 项目组 | 线下或线上业务组织单元，关联项目、机构和负责人。 | `sys_class.id`, `sys_class.class_period`, `sys_class.course_id`, `sys_class.campus_id`, `sys_class.head_teacher_id` |
| 项目组期数 | 项目组的期次标识。 | `sys_class.class_period` |
| 机构 | 业务场地或机构信息。 | `sys_campus.id`, `sys_campus.campus_location`, `sys_campus.manager_name` |
| 负责人 | 项目组负责顾问或管理顾问。 | `sys_class.head_teacher_id`, `sys_user.id` |
| 项目组日程 | 项目组在具体日期的项目安排，包含顾问、项目详情、项目内容和服务类型。 | `sys_class_schedule.class_id`, `sys_class_schedule.teacher_id`, `sys_class_schedule.schedule_date`, `sys_class_schedule.course_detail_id`, `sys_class_schedule.class_type` |
| 服务类型 | 日程记录中的项目类型。 | `sys_class_schedule.class_type` |
| 值班安排 | 项目组或机构相关的值班记录。 | `sys_class_duty` |

## 常用状态值

| 对象 | 字段 | 值 | 含义 |
| --- | --- | --- | --- |
| 项目 | `sys_course.service_mode` | `ONLINE` | 线上 |
| 项目 | `sys_course.service_mode` | `OFFLINE` | 线下 |
| 项目组日程 | `sys_class_schedule.class_type` | `CLASS` | 常规服务 |
| 项目组日程 | `sys_class_schedule.class_type` | `SELF_STUDY` | 自习 |
| 项目组日程 | `sys_class_schedule.class_type` | `HOLIDAY` | 放假 |

## 常用关联

| 关系 | 连接字段 |
| --- | --- |
| 项目组关联项目 | `sys_class.course_id = sys_course.id` |
| 项目组关联机构 | `sys_class.campus_id = sys_campus.id` |
| 项目组关联负责人 | `sys_class.head_teacher_id = sys_user.id` |
| 项目关联项目阶段 | `sys_course.id = sys_course_detail.course_id` |
| 项目组关联日程 | `sys_class.id = sys_class_schedule.class_id` |
| 日程关联服务顾问 | `sys_class_schedule.teacher_id = sys_user.id` |
| 日程关联项目详情 | `sys_class_schedule.course_detail_id = sys_course_detail.id` |
| 用户关联项目组 | `student.class_id = sys_class.id` |

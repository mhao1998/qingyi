---
title: "QingYi 指标口径：用户管理"
type: text-to-sql-metrics
system: qingyi
businessDomain: "用户管理"
resourceUri: "bear://qingyi/text-to-sql/metrics/student"
---

# QingYi 指标口径：用户管理

## 业务域说明

用户档案、用户状态、项目组归属、用户产品、用户服务和回访。

## 指标口径

| 指标 | 业务含义 | 计算口径 | 主表 | 时间字段 | 可用维度 |
| --- | --- | --- | --- | --- | --- |
| 用户总数 | 用户档案总数量。 | `COUNT(student.id)` | `student` | `created_at` | 状态、服务方式、项目组、来源、方向、批次 |
| 启用用户数 | 当前状态为启用的用户数量。 | `COUNT(student.id)` where `student.status = 'ACTIVE'` | `student` | `created_at` | 服务方式、项目组、来源、方向、批次 |
| 停用用户数 | 当前状态为停用的用户数量。 | `COUNT(student.id)` where `student.status = 'INACTIVE'` | `student` | `created_at` | 服务方式、项目组、来源、方向、批次 |
| 线上用户数 | 服务方式为线上的用户数量。 | `COUNT(student.id)` where `student.service_mode = 'ONLINE'` | `student` | `created_at` | 状态、来源、方向、批次 |
| 线下用户数 | 服务方式为线下的用户数量。 | `COUNT(student.id)` where `student.service_mode = 'OFFLINE'` | `student` | `created_at` | 状态、项目组、机构、来源、方向、批次 |
| 项目组用户数 | 每个项目组下的用户数量。 | `COUNT(student.id)` group by `student.class_id` | `student` | `created_at` | 项目组、项目、机构、负责人 |
| 已购产品用户数 | 有用户产品关系的去重用户数量。 | `COUNT(DISTINCT student_product.student_id)` | `student_product` | `created_at` | 产品、产品状态、日期 |
| 启用产品用户数 | 已开通启用产品的去重用户数量。 | `COUNT(DISTINCT student_product.student_id)` where `student_product.status = 'ACTIVE'` | `student_product` | `created_at` | 产品、日期 |
| SOP 分配数 | 已分配 SOP 的记录数量。 | `COUNT(student_sop.id)` where `student_sop.status = 'ASSIGNED'` | `student_sop` | `sop_time` 或 `created_at` | 导师、用户、日期 |

## 口径说明

- “在读”“有效”“活跃”不是单一字段，未明确时不要等同于 `student.status = 'ACTIVE'`；可按业务确认后扩展为正式指标。
- 涉及手机号、密码等敏感字段时，指标统计一般不需要查询明细值。

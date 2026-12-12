---
title: "QingYi 业务术语：订单支付"
type: text-to-sql-business-terms
system: qingyi
businessDomain: "订单支付"
resourceUri: "bear://qingyi/text-to-sql/business/order"
---

# QingYi 业务术语：订单支付

## 业务域说明

项目产品、预支付订单、支付流水、退款流水和用户已购产品。

## 核心业务术语

| 术语 | 含义 | 主要表字段 |
| --- | --- | --- |
| 产品 / 项目产品 | 可售卖的项目产品，包含项目内容、服务方式和价格。 | `order_product.id`, `order_product.course_content`, `order_product.service_mode`, `order_product.price` |
| 预支付订单 | 用户发起购买后生成的待支付或已支付订单，用于记录产品原价、优惠金额和预支付状态。 | `prepay_order.order_no`, `prepay_order.product_id`, `prepay_order.product_amount`, `prepay_order.discount_amount`, `prepay_order.order_status` |
| 支付订单 / 支付流水 | 实际支付流水，记录支付订单号、支付金额、支付状态和支付成功时间。 | `order_payment.order_no`, `order_payment.order_amount`, `order_payment.status`, `order_payment.pay_success_time` |
| 支付成功订单 | 支付状态为成功的支付订单。 | `order_payment.status = 'SUCCESS'` |
| 退款订单 / 退款流水 | 针对原支付订单发起的退款流水，记录退款金额、退款状态、退款原因和退款成功时间。 | `order_refund.refund_order_no`, `order_refund.payment_order_no`, `order_refund.refund_amount`, `order_refund.status`, `order_refund.refund_success_time` |
| 退款成功订单 | 退款状态为成功的退款订单。 | `order_refund.status = 'SUCCESS'` |
| 用户已购产品 | 用户与项目产品的开通关系，来源可以追溯到支付订单。 | `student_product.student_id`, `student_product.product_id`, `student_product.source_order_no`, `student_product.status` |
| 线上产品 / 线下产品 | 按产品服务方式区分的项目产品。 | `order_product.service_mode = 'ONLINE'`, `order_product.service_mode = 'OFFLINE'` |
| 客单价 | 支付成功金额除以支付成功订单数。 | 指标口径见订单支付指标资源 |

## 常用状态值

| 对象 | 字段 | 值 | 含义 |
| --- | --- | --- | --- |
| 预支付订单 | `prepay_order.order_status` | `PENDING_PAYMENT` | 待支付 |
| 预支付订单 | `prepay_order.order_status` | `PAID` | 已支付 |
| 预支付订单 | `prepay_order.order_status` | `CANCELED` | 已取消 |
| 支付订单 | `order_payment.status` | `INIT` | 初始化 |
| 支付订单 | `order_payment.status` | `FAIL` | 失败 |
| 支付订单 | `order_payment.status` | `PROCESSING` | 处理中 |
| 支付订单 | `order_payment.status` | `SUCCESS` | 成功 |
| 支付订单 | `order_payment.status` | `TIMEOUT` | 超时 |
| 退款订单 | `order_refund.status` | `INIT` | 初始化 |
| 退款订单 | `order_refund.status` | `PROCESSING` | 处理中 |
| 退款订单 | `order_refund.status` | `SUCCESS` | 成功 |
| 退款订单 | `order_refund.status` | `FAIL` | 失败 |
| 退款订单 | `order_refund.status` | `CLOSED` | 关闭 |
| 用户产品 | `student_product.status` | `ACTIVE` | 启用 |
| 用户产品 | `student_product.status` | `INACTIVE` | 停用 |

## 常用关联

| 关系 | 连接字段 |
| --- | --- |
| 支付订单关联预支付订单 | `order_payment.prepay_order_no = prepay_order.order_no` |
| 预支付订单关联支付订单 | `prepay_order.order_no = order_payment.prepay_order_no` |
| 支付订单关联退款订单 | `order_payment.order_no = order_refund.payment_order_no` |
| 支付订单关联产品 | `order_payment.product_id = order_product.id` |
| 预支付订单关联产品 | `prepay_order.product_id = order_product.id` |
| 产品关联用户已购产品 | `order_product.id = student_product.product_id` |
| 用户已购产品关联来源支付订单 | `student_product.source_order_no = order_payment.order_no` |

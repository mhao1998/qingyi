import { LockOutlined, UserOutlined } from '@ant-design/icons';
import { App, Button, Form, Input, Typography } from 'antd';
import { useState } from 'react';
import { useAuth } from '../auth';
import { errorText } from '../error-text';

const { Text, Title } = Typography;

export default function LoginPage() {
  const { message } = App.useApp();
  const { login } = useAuth();
  const [submitting, setSubmitting] = useState(false);

  const submit = async (values: { username: string; password: string }) => {
    setSubmitting(true);
    try {
      await login(values.username.trim(), values.password);
      message.success('登录成功');
    } catch (error: any) {
      message.error(errorText(error, '登录失败，请检查账号口令'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-stage">
      <div className="login-card">
        <div className="login-brand">
          <span className="brand-mark">Q</span>
          <div>
            <Title level={3} style={{ margin: 0 }}>
              qingyi 运营工作台
            </Title>
            <Text type="secondary">跨境商品开发与 Listing 运营多 Agent 平台</Text>
          </div>
        </div>

        <Form layout="vertical" onFinish={submit} requiredMark={false} initialValues={{ username: 'admin' }}>
          <Form.Item
            label="账号"
            name="username"
            rules={[{ required: true, message: '请输入账号' }]}
          >
            <Input prefix={<UserOutlined />} placeholder="admin" autoComplete="username" />
          </Form.Item>
          <Form.Item
            label="口令"
            name="password"
            rules={[{ required: true, message: '请输入口令' }]}
          >
            <Input.Password
              prefix={<LockOutlined />}
              placeholder="请输入口令"
              autoComplete="current-password"
            />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={submitting}>
            登录
          </Button>
        </Form>

        <div className="login-hint">
          <Text type="secondary">
            首次启动会自动创建管理员 account：<code>admin</code> / <code>qingyi123</code>
            ，口令可用环境变量 <code>YF_AUTH_DEFAULT_PASSWORD</code> 覆盖，登录后请尽快改掉。
          </Text>
        </div>
      </div>
    </div>
  );
}

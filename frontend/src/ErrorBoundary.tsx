import { Component, type ErrorInfo, type ReactNode } from 'react';
import { Button, Result, Typography } from 'antd';

type Props = {
  children: ReactNode;
  /** 路由变化时传入新 key，可让出错页面在切换路由后自动恢复 */
  resetKey?: string;
};

type State = {
  error: Error | null;
};

const { Paragraph, Text } = Typography;

/**
 * 页面级错误边界：单个页面渲染异常时只替换内容区，不拖垮整个 Shell。
 * 没有它的话，一个页面抛错会让 #root 整棵树卸载成白屏，用户看不出是哪一步坏了。
 */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidUpdate(prevProps: Props) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ErrorBoundary] 页面渲染异常', error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    return (
      <Result
        status="error"
        title="页面渲染出错"
        subTitle="其他功能不受影响，可切换左侧菜单继续操作；若持续报错请把下面的信息反馈给开发。"
        extra={[
          <Button type="primary" key="retry" onClick={() => this.setState({ error: null })}>
            重试
          </Button>,
          <Button key="reload" onClick={() => window.location.reload()}>
            整页刷新
          </Button>,
        ]}
      >
        <Paragraph>
          <Text strong>{error.name}</Text>：<Text code>{error.message}</Text>
        </Paragraph>
      </Result>
    );
  }
}

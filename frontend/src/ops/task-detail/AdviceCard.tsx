/** G2 的 Agent 建议卡：规则推断，不调用模型，建议不替代人工确认。 */
import { Alert, Card, Space, Typography } from 'antd';
import { briefAdvice } from '../../agent-advice';
import type { BriefLike, ComparisonLike } from '../../agent-advice';

const { Text } = Typography;

export default function AdviceCard({
  brief,
  comparison,
}: {
  brief?: BriefLike;
  comparison?: ComparisonLike;
}) {
  const advices = briefAdvice(brief, comparison);
  if (!advices.length) return null;
  return (
    <Card
      size="small"
      title="Agent 建议"
      extra={<Text type="secondary">规则生成 · 人工确认</Text>}
    >
      <Space direction="vertical" style={{ width: '100%' }} size={8}>
        {advices.map((advice) => (
          <Alert
            key={advice.code}
            type={advice.level === 'warning' ? 'warning' : 'info'}
            showIcon
            message={advice.title}
            description={advice.detail}
          />
        ))}
      </Space>
    </Card>
  );
}

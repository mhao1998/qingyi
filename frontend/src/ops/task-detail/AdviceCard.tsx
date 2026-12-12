/** G2 的 Agent 建议卡：规则推断，不调用模型，建议不替代人工确认。 */
import { Alert, Card, Space, Typography } from 'antd';
import { briefAdvice } from '../../agent-advice';
import type { BriefLike, ComparisonLike } from '../../agent-advice';

const { Text } = Typography;

export default function AdviceCard({
  brief,
  comparison,
  advice,
}: {
  brief?: BriefLike;
  comparison?: ComparisonLike;
  advice?: { source?: string; model?: string | null; items?: Array<Record<string, any>> };
}) {
  const local = briefAdvice(brief, comparison);
  const items = advice?.items?.length ? advice.items : local;
  if (!items.length) return null;
  const sourceLabel =
    advice?.source === 'llm'
      ? `模型生成 · 已校验${advice.model ? `（${advice.model}）` : ''}`
      : '规则生成 · 人工确认';
  return (
    <Card
      size="small"
      title="Agent 建议"
      extra={<Text type="secondary">{sourceLabel}</Text>}
    >
      <Space direction="vertical" style={{ width: '100%' }} size={8}>
        {items.map((item) => (
          <Alert
            key={String(item.code)}
            type={item.level === 'warning' ? 'warning' : 'info'}
            showIcon
            message={String(item.title || '')}
            description={String(item.detail || '')}
          />
        ))}
      </Space>
    </Card>
  );
}

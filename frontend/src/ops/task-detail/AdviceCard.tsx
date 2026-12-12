/** G2 的 Agent 建议卡：规则推断，不调用模型，建议不替代人工确认。 */
import { Alert, Button, Card, Space, Typography } from 'antd';
import { briefAdvice } from '../../agent-advice';
import type { BriefLike, ComparisonLike } from '../../agent-advice';

const { Text } = Typography;

export default function AdviceCard({
  brief,
  comparison,
  advice,
  onApply,
}: {
  brief?: BriefLike;
  comparison?: ComparisonLike;
  advice?: { source?: string; model?: string | null; items?: Array<Record<string, any>> };
  onApply?: (apply: Record<string, any>) => void;
}) {
  const local = briefAdvice(brief, comparison);
  const items: Array<Record<string, any>> = (
    advice?.items?.length ? advice.items : local
  ) as Array<Record<string, any>>;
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
            action={
              item.apply && onApply ? (
                <Button size="small" onClick={() => onApply(item.apply)}>
                  采用
                </Button>
              ) : undefined
            }
          />
        ))}
      </Space>
    </Card>
  );
}

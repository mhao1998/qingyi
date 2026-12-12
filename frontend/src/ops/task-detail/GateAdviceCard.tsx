/** G1/G3/G4 的 Gate 建议卡：模型生成或规则兜底，带证据与可选「采用」。 */
import { Alert, Button, Card, Space, Typography } from 'antd';

const { Text } = Typography;

export default function GateAdviceCard({
  advice,
  onApply,
}: {
  advice?: { gate?: string | null; source?: string; model?: string | null; items?: Array<Record<string, any>> };
  onApply?: (apply: Record<string, any>) => void;
}) {
  const items = advice?.items || [];
  if (!advice?.gate || !items.length) return null;
  const sourceLabel =
    advice.source === 'llm'
      ? `模型生成 · 已校验${advice.model ? `（${advice.model}）` : ''}`
      : '规则生成 · 人工确认';
  return (
    <Card size="small" title={`Gate 建议（${advice.gate}）`} extra={<Text type="secondary">{sourceLabel}</Text>}>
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

import { Tag } from 'antd';
import { useState, type ReactNode } from 'react';

const SITE: Record<string, string> = {
  SG: '新加坡',
  MY: '马来西亚',
  TH: '泰国',
  ID: '印尼',
  VN: '越南',
  PH: '菲律宾',
  CN: '中国',
  US: '美国',
};

const TONES: Record<string, { bg: string; color: string }> = {
  clay: { bg: '#f3ddd2', color: '#7b4632' },
  moss: { bg: '#dde8dd', color: '#355944' },
  sky: { bg: '#dde8ef', color: '#335a70' },
  sand: { bg: '#f1e8d2', color: '#6f5a2c' },
  rose: { bg: '#f0dcdf', color: '#764049' },
  slate: { bg: '#e3e6e5', color: '#42514c' },
  paper: { bg: '#f6f3eb', color: '#6b6553' },
};

export const siteName = (code: string) => SITE[code] || code;

export const money = (value: number, currency = 'USD') => {
  const amount = Number(value || 0);
  if (currency === 'THB') return `฿${amount.toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
  if (currency === 'CNY') return `¥${amount.toFixed(2)}`;
  return `$${amount.toFixed(2)}`;
};

export function statusColor(status: string): string {
  if (['合格', '已通过', '可上架', '通过', 'PASS'].includes(status)) return 'green';
  if (['不合格', '已驳回', '驳回', 'ERROR'].includes(status)) return 'red';
  if (['待审', '待确认', '待补', '兜底待审', '观察'].includes(status)) return 'gold';
  if (['准入中', '已入队', '待准入'].includes(status)) return 'blue';
  return 'default';
}

export function ProductThumb({ item, size = 48 }: { item: any; size?: number }) {
  const [broken, setBroken] = useState(false);
  const tone = TONES[item?.tone] || TONES.paper;
  const label = String(item?.art || item?.type || item?.title || '商品').slice(0, 1).toUpperCase();
  if (item?.image && !broken) {
    return (
      <img
        src={item.image}
        alt={item.title || ''}
        onError={() => setBroken(true)}
        style={{ width: size, height: size, borderRadius: size > 60 ? 12 : 9, objectFit: 'cover', flex: '0 0 auto' }}
      />
    );
  }
  return (
    <div
      style={{
        width: size,
        height: size,
        borderRadius: size > 60 ? 12 : 9,
        background: tone.bg,
        color: tone.color,
        display: 'grid',
        placeItems: 'center',
        fontFamily: 'Bahnschrift, Microsoft YaHei UI, sans-serif',
        fontWeight: 700,
        fontSize: size > 60 ? 24 : 15,
        flex: '0 0 auto',
      }}
    >
      {label}
    </div>
  );
}

export function PageHead({ eyebrow, title, sub, actions }: { eyebrow: string; title: string; sub: string; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <div className="eyebrow">
          <span className="eyebrow-dot" />
          {eyebrow}
        </div>
        <h1>{title}</h1>
        <p className="page-sub">{sub}</p>
      </div>
      {actions ? <div className="page-actions">{actions}</div> : null}
    </div>
  );
}

export function StatGrid({ items }: { items: { label: string; value: ReactNode; suffix?: string; meta?: string }[] }) {
  return (
    <div className="ops-stat-grid">
      {items.map((item) => (
        <div className="ops-stat-card" key={item.label}>
          <div className="ops-stat-label">{item.label}</div>
          <div className="ops-stat-value">
            {item.value}
            {item.suffix ? <small>{item.suffix}</small> : null}
          </div>
          {item.meta ? <div className="ops-stat-meta">{item.meta}</div> : null}
        </div>
      ))}
    </div>
  );
}

const SOURCE_LABEL: Record<string, string> = {
  SHOPEE_LISTING: '知虾商品图',
  SUPPLIER_DELIVERY: '供应商实拍',
  AI_GENERATED: 'AI 生成',
  LOCAL_UPLOAD: '本地上传',
};

export function SourceTag({ type, verified }: { type: string; verified?: boolean }) {
  const label = SOURCE_LABEL[type] || type || '未登记';
  return (
    <Tag color={verified ? 'green' : 'gold'} style={{ marginInlineEnd: 0 }}>
      {label}{verified ? ' · 已核验' : ' · 待核验'}
    </Tag>
  );
}

export function StatusTag({ status }: { status: string }) {
  return <Tag color={statusColor(status)}>{status}</Tag>;
}

/// <reference types="vite/client" />
import { Button, Space, Typography } from 'antd';
import { Link } from 'react-router-dom';
import { useProduct } from '../product-context';
import demo from './creator.html?raw';

export default function CreatorPage() {
  const { product } = useProduct();
  const context = JSON.stringify({ name: product?.name, category: product?.category, site: product?.site });
  return <>
    <Space wrap style={{ marginBottom: 12 }}>
      <Link to="/selection"><Button>← 选品采集</Button></Link>
      <Typography.Text type="secondary">
        {product ? [product.site, product.category, product.name].filter(Boolean).join(' · ') : '示例商品 · HomeNest 60L'}
       　请核对目标品类与市场。仅模拟营销，不改变商品准入状态。
      </Typography.Text>
    </Space>
    <iframe title="TikTok 达人营销" key={context} data-product={context} srcDoc={demo}
      style={{ width: '100%', height: 'calc(100vh - 166px)', minHeight: 580, border: 0, borderRadius: 14 }} />
  </>;
}

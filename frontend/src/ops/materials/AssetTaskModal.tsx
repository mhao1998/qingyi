import { App, Input, Modal, Select } from 'antd';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import { errorText } from '../../error-text';

export default function AssetTaskModal({
  asset,
  defaults,
  onClose,
}: {
  asset: any;
  defaults: { name?: string; site?: string; category?: string };
  onClose: () => void;
}) {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: '', site: 'US', category: 'home' });
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    if (!asset) return;
    setForm({
      name: defaults.name || asset.id,
      site: defaults.site || 'US',
      category: defaults.category || 'home',
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asset?.id]);

  const submit = async () => {
    if (!asset) return;
    if (!form.name.trim()) {
      message.warning('请填写商品名');
      return;
    }
    setCreating(true);
    try {
      const created = await api.createTask({
        product_name: form.name.trim(),
        site: form.site,
        category: form.category,
        mode: 'NEW_PRODUCT',
        material_asset_id: asset.id,
      });
      await api.runTask(created.id);
      message.success('已从素材发起任务，正在运行');
      onClose();
      navigate(`/tasks/${created.id}`);
    } catch (error: any) {
      message.error(errorText(error, '发起任务失败'));
    } finally {
      setCreating(false);
    }
  };

  return (
    <Modal
      title="用该素材发起任务"
      open={!!asset}
      onCancel={onClose}
      onOk={submit}
      okText="创建并运行"
      cancelText="取消"
      confirmLoading={creating}
    >
      <div className="hint" style={{ marginBottom: 10 }}>
        素材 {asset?.id} · {asset?.product_id}
      </div>
      <div style={{ display: 'grid', gap: 10 }}>
        <Input
          value={form.name}
          placeholder="商品名"
          onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
        />
        <div style={{ display: 'flex', gap: 10 }}>
          <Select
            value={form.site}
            style={{ width: 130 }}
            onChange={(value) => setForm((prev) => ({ ...prev, site: value }))}
            options={[
              { value: 'US', label: '美国 US' },
              { value: 'UK', label: '英国 UK' },
              { value: 'DE', label: '德国 DE' },
              { value: 'JP', label: '日本 JP' },
            ]}
          />
          <Select
            value={form.category}
            style={{ width: 150 }}
            onChange={(value) => setForm((prev) => ({ ...prev, category: value }))}
            options={[
              { value: 'home', label: '家居 home' },
              { value: 'apparel', label: '服饰 apparel' },
              { value: 'accessories', label: '配饰 accessories' },
            ]}
          />
        </div>
      </div>
      <div className="hint" style={{ marginTop: 10 }}>
        创建后会立即运行 AI 链路，并把素材来源记为 MATERIAL_LIBRARY。
      </div>
    </Modal>
  );
}

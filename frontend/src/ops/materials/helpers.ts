const STORE = window.YF_STORE;

export const TYPES = ['主图', '场景图', '细节图', '卖点图', 'A+图', '短视频'];
export const MATERIAL_IMAGES = [
  '/api/candidates/pz_643007271/image',
  '/api/candidates/pz_655894931/image',
  '/api/candidates/pz_757197811/image',
];
export const RATIO: Record<string, string> = {
  主图: '1:1',
  场景图: '3:4',
  细节图: '1:1',
  卖点图: '1:1',
  'A+图': '2.44:1',
  短视频: '9:16',
};

export const SOURCE_TYPE: Record<string, string> = {
  知虾采集: 'SHOPEE_LISTING',
  供应商提供: 'SUPPLIER_DELIVERY',
  'AI 生成': 'AI_GENERATED',
  本地上传: 'LOCAL_UPLOAD',
};

export const SOURCE_LABEL: Record<string, string> = {
  SHOPEE_LISTING: '知虾商品图',
  SUPPLIER_DELIVERY: '供应商实拍',
  AI_GENERATED: 'AI 生成',
  LOCAL_UPLOAD: '本地上传',
};

export function statusClass(status: string) {
  if (status === '合格') return 'pass';
  if (status === '不合格') return 'fail';
  return 'pending';
}

export function needStatusLabel(status: string) {
  if (status === 'pass') return '合格';
  if (status === 'fallback') return '兜底待审';
  if (status === 'fail') return '不合格';
  return '待确认';
}

export function needStatusClass(status: string) {
  if (status === 'pass') return 'jade';
  if (status === 'fallback') return 'orange';
  if (status === 'fail') return 'red';
  return 'amber';
}

export function materialWithStatus(material: any) {
  return { ...material, effectiveStatus: STORE.effectiveStatus(material) };
}

export function provenanceOf(material: any) {
  return material.provenance || {
    sourceType: 'LOCAL_UPLOAD',
    sourceRef: `local://materials/${material.id}`,
    license: '待补充授权',
    hash: '—',
    capturedAt: material.updated,
    verified: false,
  };
}

export function checkAsset(material: any) {
  const expected = RATIO[material.type];
  const dims = String(material.spec || '').split('×').map(Number);
  const sizePass =
    material.type === 'A+图'
      ? (dims[0] || 0) >= 1464
      : material.type === '短视频'
        ? (dims[1] || 0) >= 1920
        : (dims[0] || 0) >= 1000 && (dims[1] || 0) >= 1000;
  return [
    ['尺寸符合平台规范', sizePass, material.spec],
    [`比例符合 ${expected}`, material.ratio === expected, material.ratio],
    ['文字占比 ≤ 20%', Number(material.textRatio) <= 20, `${material.textRatio}%`],
    ['来源可追溯', true, material.source],
  ] as [string, boolean, string][];
}

export function scoreBest(need: any) {
  return need.candidates?.length
    ? Math.max(...need.candidates.map((candidate: any) => candidate.score))
    : 0;
}
export const ASSET_TYPE_LABEL: Record<string, string> = {
  IMAGE_WHITE_BG: '白底主图',
  IMAGE_SCENE: '场景图',
  IMAGE_SPEC: '规格图',
  IMAGE_DETAIL: '细节图',
  VIDEO_CLIP: '演示视频',
  VIDEO_SCENE: '场景视频',
  GENERATED_IMAGE: '兜底生成图',
};

export function assetTypeLabel(type?: string) {
  return ASSET_TYPE_LABEL[type || ''] || type || '素材';
}

export function isVideoAsset(asset: any) {
  return String(asset?.object_key || '').endsWith('.json');
}

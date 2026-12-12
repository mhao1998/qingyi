/**
 * 站内下载：fetch → Blob → 触发保存，全程停在当前页。
 *
 * 不用 window.open / target="_blank"：那样会把用户甩到一个裸标签页，
 * 一旦后端不可用，那个标签页就停在错误页上，回不到工作台。
 * 失败时抛错，由调用方用 message 提示，页面状态不变。
 */
export async function downloadUrl(url: string, fallbackName?: string): Promise<string> {
  const response = await fetch(url, { credentials: 'same-origin' });
  if (!response.ok) {
    let detail = `下载失败（HTTP ${response.status}）`;
    try {
      const data = await response.json();
      if (typeof data?.detail === 'string') {
        detail = data.detail;
      }
    } catch {
      /* 非 JSON 响应保持默认文案 */
    }
    throw new Error(detail);
  }

  const disposition = response.headers.get('content-disposition') || '';
  const matched = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition);
  const filename =
    (matched?.[1] ? decodeURIComponent(matched[1]) : '') ||
    fallbackName ||
    url.split('?')[0].split('/').pop() ||
    'download';

  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
  return filename;
}

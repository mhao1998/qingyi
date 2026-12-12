/** Amazon 上架页的纯函数：解析、拼装与浏览器下载。 */

/** 按行切分并去掉空行。 */
export function parseLines(text: string): string[] {
  return text.split('\n').map((line) => line.trim()).filter(Boolean);
}

/** `key: value` 逐行文本 → 规格字典；没有冒号的行忽略。 */
export function parseSpecs(text: string): Record<string, string> {
  const specs: Record<string, string> = {};
  parseLines(text).forEach((line) => {
    const index = line.indexOf(':');
    if (index > 0) specs[line.slice(0, index).trim()] = line.slice(index + 1).trim();
  });
  return specs;
}

/** 规格字典 → `key: value` 逐行文本。 */
export function specText(specs: Record<string, string>): string {
  return Object.entries(specs).map(([key, value]) => `${key}: ${value}`).join('\n');
}

/** 把候选商品压成方案草稿：卖点与规格都明确标出「待补」的字段。 */
export function candidateDraftText(candidate: any): { selling: string; specs: string } {
  const sales =
    candidate.monthly_sales == null ? '未采集' : `${Number(candidate.monthly_sales).toLocaleString()} 件/月`;
  const rating = candidate.rating == null ? '未采集' : Number(candidate.rating).toFixed(1);
  const reviews =
    candidate.reviews == null ? '未采集' : `${Number(candidate.reviews).toLocaleString()} 条`;
  const selling = [
    `市场表现: 近 30 天销量 ${sales}，评分 ${rating}，评论 ${reviews}`,
    `价格定位: ฿${candidate.price}，泰国站${candidate.price_band || '价格带待补'}`,
    `使用场景: ${candidate.category || '家居'}，适合小户型与租房收纳（类目推断）`,
    `结构卖点: 折叠 / 收纳结构以供应商打样与实拍为准，待补 3 个核心卖点`,
    `合规提示: 当前为导入草稿，品牌词与绝对化用语需人工复核`,
  ];
  const specs = [
    `商品ID: ${candidate.itemid || candidate.id}`,
    `类目: ${candidate.category || '待补'}`,
    `价格: ฿${candidate.price}`,
    `数据来源: ${candidate.source || 'Priceza'}`,
    `尺寸: 待补（候选页未提供）`,
    `材质: 待补（候选页未提供）`,
    `承重: 待补（候选页未提供）`,
  ];
  return { selling: selling.join('\n'), specs: specs.join('\n') };
}

/** 前端直接生成文件并触发保存（不访问后端）。 */
export function download(filename: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

import { describe, expect, it } from 'vitest';
import { FALLBACK, taskAmazonCategory } from './constants';
import { candidateDraftText, parseLines, parseSpecs, specText } from './helpers';

describe('parseLines', () => {
  it('去空行与首尾空格', () => {
    expect(parseLines(' a \n\n b\n')).toEqual(['a', 'b']);
  });
});

describe('parseSpecs / specText', () => {
  it('按第一个冒号切分，值里的冒号保留', () => {
    expect(parseSpecs('Size: 19 x 7 cm\nNote: A: B')).toEqual({
      Size: '19 x 7 cm',
      Note: 'A: B',
    });
  });

  it('没有冒号的行被忽略', () => {
    expect(parseSpecs('Size: 19 cm\n随便一行')).toEqual({ Size: '19 cm' });
  });

  it('与 specText 互为逆操作', () => {
    expect(parseSpecs(specText(FALLBACK.specs))).toEqual(FALLBACK.specs);
  });
});

describe('candidateDraftText', () => {
  it('缺字段时明确标未采集 / 待补，不假装有数据', () => {
    const draft = candidateDraftText({ id: 'pz_1', price: 499 });
    expect(draft.selling).toContain('销量 未采集');
    expect(draft.selling).toContain('评分 未采集');
    expect(draft.selling).toContain('价格带待补');
    expect(draft.specs).toContain('尺寸: 待补');
    expect(draft.specs).toContain('材质: 待补');
    expect(draft.specs).toContain('承重: 待补');
  });

  it('有数据时按采集口径写进草稿', () => {
    const draft = candidateDraftText({
      id: 'pz_2',
      itemid: '555',
      price: 730,
      price_band: '合适',
      monthly_sales: 1200,
      rating: 4.6,
      reviews: 340,
      category: '家居收纳',
      source: 'Priceza',
    });
    expect(draft.selling).toContain('1,200 件/月');
    expect(draft.selling).toContain('评分 4.6');
    expect(draft.selling).toContain('泰国站合适');
    expect(draft.specs).toContain('商品ID: 555');
    expect(draft.specs).toContain('数据来源: Priceza');
  });
});

describe('taskAmazonCategory', () => {
  it('优先用方案里的中文类目映射', () => {
    expect(taskAmazonCategory({ category: '家居收纳' }, { category: 'home' })).toBe(
      'Home & Kitchen > Storage & Organization',
    );
  });

  it('方案无映射时按任务 category 兜底', () => {
    expect(taskAmazonCategory({}, { category: 'home' })).toBe(
      'Home & Kitchen > Storage & Organization',
    );
    expect(taskAmazonCategory({}, { category: 'pet' })).toBe('');
  });
});

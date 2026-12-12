import { describe, expect, it } from 'vitest';
import { briefAdvice } from './agent-advice';

describe('briefAdvice', () => {
  it('没有方案时不产出建议', () => {
    expect(briefAdvice(undefined, undefined)).toEqual([]);
  });

  it('毛利低于安全线时提示提价', () => {
    const advices = briefAdvice(
      { target_price: 40, break_even_price: 30, target_margin: 0.12 },
      undefined,
    );
    expect(advices[0].code).toBe('margin_low');
    expect(advices[0].level).toBe('warning');
    expect(advices[0].detail).toContain('37.50');
  });

  it('有更低到岸成本的已验证供应商时提示切换', () => {
    const advices = briefAdvice(
      { target_price: 40, break_even_price: 30, target_margin: 0.4 },
      {
        recommended_supplier_id: 's1',
        quotes: [
          { supplier_id: 's1', name: 'A', price: 20, shipping_cost: 3, verified: true },
          { supplier_id: 's2', name: 'B', price: 18, shipping_cost: 2, verified: true },
        ],
      },
    );
    expect(advices[0].code).toBe('supplier_better');
    expect(advices[0].detail).toContain('低 3.00');
  });

  it('痛点没有写进依据时提示补卖点', () => {
    const advices = briefAdvice(
      {
        target_price: 40,
        break_even_price: 30,
        target_margin: 0.4,
        pain_points: ['结构不稳'],
        selling_point_basis: ['好评集中在「容量/收纳」，核心卖点未改动'],
      },
      undefined,
    );
    expect(advices[0].code).toBe('pain_uncovered');
  });

  it('各项正常时给出可直接确认', () => {
    const advices = briefAdvice(
      {
        target_price: 40,
        break_even_price: 30,
        target_margin: 0.4,
        pain_points: ['结构不稳'],
        selling_point_basis: ['差评「结构不稳」6 次 → 副卖点：加强框架'],
      },
      {
        recommended_supplier_id: 's1',
        quotes: [{ supplier_id: 's1', name: 'A', price: 18, shipping_cost: 2, verified: true }],
      },
    );
    expect(advices).toHaveLength(1);
    expect(advices[0].code).toBe('no_action');
  });
});

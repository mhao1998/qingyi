/** G2 的 Agent 建议：基于成本表、供应商比价与卖点依据的规则推断，不调用模型。 */

export interface BriefLike {
  target_price?: number;
  break_even_price?: number;
  target_margin?: number;
  core_selling_point?: string;
  secondary_points?: string[];
  pain_points?: string[];
  selling_point_basis?: string[];
  cost_breakdown?: Record<string, number>;
}

export interface ComparisonLike {
  quotes?: Array<Record<string, any>>;
  recommended_supplier_id?: string;
}

export type AdviceLevel = 'info' | 'warning';

export interface Advice {
  code: string;
  level: AdviceLevel;
  title: string;
  detail: string;
}

const MARGIN_FLOOR = 0.2;

export function briefAdvice(brief?: BriefLike, comparison?: ComparisonLike): Advice[] {
  if (!brief) return [];
  const advices: Advice[] = [];
  const margin = Number(brief.target_margin ?? NaN);
  const breakEven = Number(brief.break_even_price || 0);

  if (Number.isFinite(margin) && margin < MARGIN_FLOOR) {
    const suggested = breakEven > 0 ? breakEven / (1 - MARGIN_FLOOR) : Number(brief.target_price || 0);
    advices.push({
      code: 'margin_low',
      level: 'warning',
      title: `毛利率 ${(margin * 100).toFixed(1)}%，低于 ${MARGIN_FLOOR * 100}% 安全线`,
      detail: `建议提价到约 ${suggested.toFixed(2)}，或换到岸成本更低的供应商后重新折算毛利。`,
    });
  }

  const quotes = comparison?.quotes || [];
  const recommended = comparison?.recommended_supplier_id;
  const current = quotes.find((quote) => quote?.supplier_id === recommended);
  const viable: Array<Record<string, any>> = quotes
    .filter((quote) => quote?.verified && Number(quote?.price) > 0)
    .map((quote) => ({
      ...quote,
      landed: Number(quote.price) + Number(quote.shipping_cost || 0),
    }))
    .sort((a, b) => Number(a.landed) - Number(b.landed));
  const best = viable[0];
  if (best && best.supplier_id !== recommended) {
    const currentLanded = current
      ? Number(current.price) + Number(current.shipping_cost || 0)
      : null;
    advices.push({
      code: 'supplier_better',
      level: 'info',
      title: `有更低的已验证到岸成本：${best.name || best.supplier_id}`,
      detail:
        currentLanded === null
          ? `报价+运费 ${best.landed.toFixed(2)}，当前采用项未标记已验证，建议核对后再切换。`
          : `报价+运费 ${best.landed.toFixed(2)}，比当前采用低 ${(currentLanded - best.landed).toFixed(2)}；切换后会重算成本表、MOQ 与交期。`,
    });
  }

  const pains = brief.pain_points || [];
  const basis = brief.selling_point_basis || [];
  const uncovered = pains.filter((pain) => !basis.some((line) => line.includes(pain)));
  if (uncovered.length) {
    advices.push({
      code: 'pain_uncovered',
      level: 'warning',
      title: `差评痛点「${uncovered[0]}」还没落到卖点`,
      detail: '建议在 G2 编辑方案，把对应的应对卖点补进副卖点后再确认。',
    });
  }

  if (!advices.length) {
    advices.push({
      code: 'no_action',
      level: 'info',
      title: '暂无调整建议',
      detail: '毛利、供应商与卖点覆盖都在安全范围内，可直接确认方案。',
    });
  }
  return advices;
}

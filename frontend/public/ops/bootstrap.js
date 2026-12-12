/* 启动引导：把后端真实候选（Priceza 泰国公开数据）注入前端。
 *
 * 不覆盖 mock.js 的 YF_DATA.products，而是放进 YF_DATA.realProducts，
 * 这样内容创作页仍然可以用原演示数据，选品/合格判定页优先读真实候选。
 */
window.YF_BOOTSTRAP = async function bootstrap() {
  try {
    const response = await fetch('/api/candidates?limit=500', {
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) return false;
    const data = await response.json();
    if (!data.products || !data.products.length) return false;
    window.YF_DATA.realProducts = data.products;
    window.YF_DATA.realCategories = data.categories || [];
    window.YF_DATA.realSites = data.sites || [];
    window.YF_DATA.realMeta = data.meta || {};
    window.YF_DATA.realSource = 'priceza';
    console.info(
      `[YF] loaded ${data.products.length} real candidates from Priceza (${data.meta && data.meta.fetched_at})`,
    );
    return true;
  } catch (error) {
    console.warn('[YF] bootstrap failed, fallback to mock data', error);
    return false;
  }
};

/* 单一 Mock 数据源：字段按知虾 Shopee MCP 商品结构设计，页面只读这里。 */
const YF_DATA = {
  sites: [
    { code: 'SG', label: '新加坡', currency: 'SGD' },
    { code: 'MY', label: '马来西亚', currency: 'MYR' },
    { code: 'TH', label: '泰国', currency: 'THB' },
    { code: 'ID', label: '印尼', currency: 'IDR' },
    { code: 'VN', label: '越南', currency: 'VND' },
    { code: 'PH', label: '菲律宾', currency: 'PHP' }
  ],
  categories: ['家居收纳', '厨房用品', '消费电子', '宠物用品', '小家电', '服饰配件', '箱包'],
  products: [
    {
      id: 'p1', itemid: '2849173620', title: 'Foldable Storage Box 60L Oxford Fabric 折叠收纳箱',
      site: 'SG', category: '家居收纳', price: 12.9, price_local: 'S$16.90',
      monthly_sales: 1200, historical_sold: 18400, rating: 4.8, reviews: 3421, likes: 5620,
      shop: 'HomeNest SG', shop_location: 'Singapore', trend: [62, 68, 64, 72, 78, 74, 84],
      admission: 86, status: '待准入', source: '知虾采集', updated: '2 分钟前',
      art: 'box', tone: 'clay', ip_risk: false, title_len: 58, bullets: 5, search_bytes: 210,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['storage box', 'foldable organizer', 'closet storage'],
      note: '收纳类目稳定增长，价格带集中在 $10-18；竞品主图同质化，场景图有差异化空间。'
    },
    {
      id: 'p2', itemid: '3194820577', title: 'Portable Neck Fan 4000mAh Bladeless 挂脖风扇',
      site: 'MY', category: '消费电子', price: 9.8, price_local: 'RM42.90',
      monthly_sales: 3400, historical_sold: 46200, rating: 4.6, reviews: 5120, likes: 9800,
      shop: 'CoolBreeze MY', shop_location: 'Kuala Lumpur', trend: [70, 74, 80, 76, 88, 92, 95],
      admission: 78, status: '待准入', source: '知虾采集', updated: '5 分钟前',
      art: 'fan', tone: 'sky', ip_risk: false, title_len: 71, bullets: 5, search_bytes: 238,
      forbidden_hits: 1, certification: true, price_band: '合适',
      keywords: ['neck fan', 'portable fan', 'summer cooling'],
      note: '夏季需求高，但标题命中禁用词 best，必须在合规关卡拦截后再改文案。'
    },
    {
      id: 'p3', itemid: '2651039844', title: 'Silicone Food Storage Bag 8pcs Reusable 硅胶保鲜袋',
      site: 'TH', category: '厨房用品', price: 6.5, price_local: '฿229',
      monthly_sales: 860, historical_sold: 9800, rating: 4.7, reviews: 1204, likes: 2210,
      shop: 'EcoKitchen TH', shop_location: 'Bangkok', trend: [40, 44, 43, 48, 52, 50, 56],
      admission: 81, status: '待准入', source: '知虾采集', updated: '8 分钟前',
      art: 'lid', tone: 'moss', ip_risk: false, title_len: 62, bullets: 5, search_bytes: 195,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['silicone bag', 'food storage', 'eco kitchen'],
      note: '环保厨房细分需求稳定，单价低，适合作为店铺引流款。'
    },
    {
      id: 'p4', itemid: '3382917460', title: 'Pet Hair Remover Roller Reusable 宠物除毛滚筒',
      site: 'ID', category: '宠物用品', price: 3.2, price_local: 'Rp49.900',
      monthly_sales: 5800, historical_sold: 92400, rating: 4.5, reviews: 8900, likes: 15200,
      shop: 'PetCare ID', shop_location: 'Jakarta', trend: [88, 84, 90, 86, 92, 95, 91],
      admission: 74, status: '观察', source: '知虾采集', updated: '12 分钟前',
      art: 'roller', tone: 'sand', ip_risk: false, title_len: 54, bullets: 4, search_bytes: 260,
      forbidden_hits: 0, certification: false, price_band: '偏低',
      keywords: ['pet hair remover', 'lint roller', 'pet supplies'],
      note: '销量很高但客单低、五点不足、Search Terms 超字节，素材与合规都需要补。'
    },
    {
      id: 'p5', itemid: '2917460351', title: 'Mini Rice Cooker 1.2L Non-stick 迷你电饭煲',
      site: 'VN', category: '小家电', price: 18.5, price_local: '₫459.000',
      monthly_sales: 640, historical_sold: 7200, rating: 4.4, reviews: 980, likes: 1320,
      shop: 'HomeChef VN', shop_location: 'Ho Chi Minh', trend: [52, 50, 48, 46, 44, 47, 45],
      admission: 69, status: '观察', source: '知虾采集', updated: '15 分钟前',
      art: 'cooker', tone: 'rose', ip_risk: false, title_len: 66, bullets: 5, search_bytes: 180,
      forbidden_hits: 0, certification: true, price_band: '偏高',
      keywords: ['rice cooker', 'mini kitchen', 'dorm appliance'],
      note: '需求走弱、评分低于 4.5，且小家电认证要求高，建议观察。'
    },
    {
      id: 'p6', itemid: '2748105932', title: 'Travel Jewelry Organizer Case 旅行首饰收纳盒',
      site: 'PH', category: '服饰配件', price: 5.9, price_local: '₱329',
      monthly_sales: 2100, historical_sold: 26800, rating: 4.9, reviews: 2670, likes: 6100,
      shop: 'Aurelia PH', shop_location: 'Manila', trend: [55, 58, 62, 66, 70, 74, 79],
      admission: 88, status: '待准入', source: '知虾采集', updated: '18 分钟前',
      art: 'jewelry', tone: 'sand', ip_risk: false, title_len: 48, bullets: 5, search_bytes: 176,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['jewelry organizer', 'travel case', 'gift'],
      note: '高评分、礼赠属性强，素材完整，是最接近可直接上架的候选。'
    },
    {
      id: 'p7', itemid: '3058291744', title: 'Cable Organizer Clips 10pcs Adhesive 理线夹',
      site: 'SG', category: '消费电子', price: 2.8, price_local: 'S$3.90',
      monthly_sales: 7200, historical_sold: 118000, rating: 4.7, reviews: 15200, likes: 22400,
      shop: 'TidyDesk SG', shop_location: 'Singapore', trend: [90, 92, 88, 94, 96, 93, 97],
      admission: 83, status: '待准入', source: '知虾采集', updated: '22 分钟前',
      art: 'clip', tone: 'slate', ip_risk: false, title_len: 44, bullets: 5, search_bytes: 150,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['cable clips', 'desk organizer', 'cord management'],
      note: '高频刚需、低客单，适合做店铺引流和凑单款。'
    },
    {
      id: 'p8', itemid: '3126740985', title: 'Reusable Silicone Stretch Lids 12pcs 硅胶保鲜盖',
      site: 'MY', category: '厨房用品', price: 4.6, price_local: 'RM19.90',
      monthly_sales: 1800, historical_sold: 21400, rating: 4.6, reviews: 3300, likes: 5400,
      shop: 'GreenWrap MY', shop_location: 'Penang', trend: [60, 58, 62, 64, 61, 66, 68],
      admission: 79, status: '待准入', source: '知虾采集', updated: '26 分钟前',
      art: 'lid', tone: 'moss', ip_risk: false, title_len: 57, bullets: 5, search_bytes: 205,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['silicone lids', 'food cover', 'reusable'],
      note: '与硅胶保鲜袋可组厨房环保系列，降低采购与内容成本。'
    },
    {
      id: 'p9', itemid: '2473918056', title: 'Foldable Laundry Basket 50L Waterproof 可折叠脏衣篮',
      site: 'TH', category: '家居收纳', price: 7.4, price_local: '฿259',
      monthly_sales: 920, historical_sold: 14600, rating: 4.3, reviews: 410, likes: 860,
      shop: 'BaanClean TH', shop_location: 'Chiang Mai', trend: [30, 28, 32, 26, 24, 22, 20],
      admission: 66, status: '观察', source: '知虾采集', updated: '31 分钟前',
      art: 'basket', tone: 'slate', ip_risk: false, title_len: 68, bullets: 3, search_bytes: 228,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['laundry basket', 'foldable hamper', 'storage'],
      note: '评分 4.3 低于准入线，五点缺失，趋势连续下滑。'
    },
    {
      id: 'p10', itemid: '3260481739', title: 'Insulated Lunch Bag 10L Leakproof 保温午餐袋',
      site: 'VN', category: '箱包', price: 8.9, price_local: '₫219.000',
      monthly_sales: 1500, historical_sold: 19800, rating: 4.8, reviews: 2210, likes: 4300,
      shop: 'LunchGo VN', shop_location: 'Hanoi', trend: [48, 52, 56, 60, 64, 68, 72],
      admission: 85, status: '待准入', source: '知虾采集', updated: '35 分钟前',
      art: 'lunch', tone: 'clay', ip_risk: false, title_len: 52, bullets: 5, search_bytes: 188,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['lunch bag', 'insulated bag', 'leakproof'],
      note: '评分与素材完整度都高，适合作为店铺主推款。'
    }
  ],
  incoming: [
    {
      id: 'p11', itemid: '3419028573', title: 'Stackable Shoe Organizer Box 6pcs 可叠加鞋盒',
      site: 'SG', category: '家居收纳', price: 11.2, price_local: 'S$14.90',
      monthly_sales: 980, historical_sold: 8200, rating: 4.7, reviews: 760, likes: 980,
      shop: 'ShoeVault SG', shop_location: 'Singapore', trend: [44, 48, 52, 50, 56, 60, 63],
      admission: 82, status: '待准入', source: '知虾采集', updated: '刚刚',
      art: 'box', tone: 'moss', ip_risk: false, title_len: 55, bullets: 5, search_bytes: 198,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['shoe box', 'stackable storage', 'closet'],
      note: '与收纳箱同品类，可复用拍摄与内容素材。'
    },
    {
      id: 'p12', itemid: '3590182467', title: 'USB Rechargeable Mini Blender 便携榨汁杯',
      site: 'MY', category: '小家电', price: 14.6, price_local: 'RM62.90',
      monthly_sales: 2600, historical_sold: 31800, rating: 4.5, reviews: 1840, likes: 3700,
      shop: 'FreshGo MY', shop_location: 'Johor', trend: [58, 62, 66, 70, 68, 74, 78],
      admission: 76, status: '待准入', source: '知虾采集', updated: '刚刚',
      art: 'cooker', tone: 'sky', ip_risk: false, title_len: 61, bullets: 5, search_bytes: 220,
      forbidden_hits: 0, certification: true, price_band: '合适',
      keywords: ['mini blender', 'portable juicer', 'usb blender'],
      note: '小家电认证与电池运输限制需要在合规关卡确认。'
    }
  ],
  materials: [
    { id: 'm1', productId: 'p1', type: '主图', title: '白底主图 · 正面 45°', spec: '1200×1200', ratio: '1:1', textRatio: 0, source: '知虾采集', status: '合格', score: 96, tone: 'paper', updated: '今天 09:20' },
    { id: 'm2', productId: 'p1', type: '主图', title: '白底主图 · 侧面', spec: '1200×1200', ratio: '1:1', textRatio: 0, source: '供应商提供', status: '待审', score: 88, tone: 'paper', updated: '今天 09:22' },
    { id: 'm3', productId: 'p1', type: '场景图', title: '收纳场景 · 客厅', spec: '1600×2133', ratio: '3:4', textRatio: 6, source: '供应商提供', status: '待审', score: 84, tone: 'sand', updated: '今天 09:24' },
    { id: 'm4', productId: 'p1', type: '场景图', title: '促销场景 · 价格角标', spec: '1600×2133', ratio: '3:4', textRatio: 28, source: 'AI 生成', status: '不合格', score: 61, tone: 'rose', updated: '今天 09:26' },
    { id: 'm5', productId: 'p1', type: '卖点图', title: '三卖点对比图', spec: '1200×1200', ratio: '1:1', textRatio: 18, source: 'AI 生成', status: '待审', score: 79, tone: 'moss', updated: '今天 09:30' },
    { id: 'm6', productId: 'p1', type: 'A+图', title: 'A+ 品牌故事模块', spec: '1464×600', ratio: '2.44:1', textRatio: 12, source: '供应商提供', status: '待审', score: 86, tone: 'sky', updated: '今天 09:32' },
    { id: 'm7', productId: 'p1', type: '短视频', title: '折叠演示 15s', spec: '1080×1920', ratio: '9:16', textRatio: 8, source: 'AI 生成', status: '合格', score: 91, tone: 'clay', updated: '今天 09:35' },

    { id: 'm8', productId: 'p2', type: '主图', title: '白底主图 · 正面', spec: '1200×1200', ratio: '1:1', textRatio: 0, source: '知虾采集', status: '合格', score: 94, tone: 'paper', updated: '今天 09:40' },
    { id: 'm9', productId: 'p2', type: '场景图', title: '户外挂脖场景', spec: '1600×2133', ratio: '3:4', textRatio: 5, source: '供应商提供', status: '合格', score: 87, tone: 'sky', updated: '今天 09:42' },
    { id: 'm10', productId: 'p2', type: '卖点图', title: '风力档位卖点', spec: '1200×1200', ratio: '1:1', textRatio: 16, source: 'AI 生成', status: '待审', score: 80, tone: 'moss', updated: '今天 09:44' },
    { id: 'm11', productId: 'p2', type: '短视频', title: '通勤使用演示 22s', spec: '1080×1920', ratio: '9:16', textRatio: 6, source: 'AI 生成', status: '合格', score: 89, tone: 'clay', updated: '今天 09:46' },
    { id: 'm12', productId: 'p2', type: 'A+图', title: '参数对比模块', spec: '1464×600', ratio: '2.44:1', textRatio: 14, source: '供应商提供', status: '合格', score: 85, tone: 'slate', updated: '今天 09:48' },

    { id: 'm13', productId: 'p6', type: '主图', title: '白底首饰盒', spec: '1200×1200', ratio: '1:1', textRatio: 0, source: '知虾采集', status: '合格', score: 95, tone: 'paper', updated: '昨天 18:10' },
    { id: 'm14', productId: 'p6', type: '场景图', title: '梳妆台场景', spec: '1600×2133', ratio: '3:4', textRatio: 4, source: '供应商提供', status: '合格', score: 90, tone: 'sand', updated: '昨天 18:12' },
    { id: 'm15', productId: 'p6', type: '卖点图', title: '分层收纳卖点', spec: '1200×1200', ratio: '1:1', textRatio: 15, source: 'AI 生成', status: '合格', score: 84, tone: 'rose', updated: '昨天 18:14' },
    { id: 'm16', productId: 'p6', type: 'A+图', title: '材质细节模块', spec: '1464×600', ratio: '2.44:1', textRatio: 10, source: '供应商提供', status: '合格', score: 88, tone: 'sky', updated: '昨天 18:16' },
    { id: 'm17', productId: 'p6', type: '短视频', title: '开箱展示 18s', spec: '1080×1920', ratio: '9:16', textRatio: 5, source: 'AI 生成', status: '合格', score: 92, tone: 'clay', updated: '昨天 18:18' },
    { id: 'm18', productId: 'p6', type: '细节图', title: '内衬分层细节', spec: '1200×1200', ratio: '1:1', textRatio: 0, source: '供应商提供', status: '合格', score: 93, tone: 'paper', updated: '昨天 18:20' },

    { id: 'm19', productId: 'p10', type: '主图', title: '白底午餐袋', spec: '1200×1200', ratio: '1:1', textRatio: 0, source: '知虾采集', status: '合格', score: 94, tone: 'paper', updated: '昨天 16:00' },
    { id: 'm20', productId: 'p10', type: '场景图', title: '办公室带饭场景', spec: '1600×2133', ratio: '3:4', textRatio: 6, source: '供应商提供', status: '合格', score: 88, tone: 'sand', updated: '昨天 16:02' },
    { id: 'm21', productId: 'p10', type: '卖点图', title: '保温防漏卖点', spec: '1200×1200', ratio: '1:1', textRatio: 12, source: 'AI 生成', status: '合格', score: 83, tone: 'moss', updated: '昨天 16:04' },
    { id: 'm22', productId: 'p10', type: 'A+图', title: '容量对比模块', spec: '1464×600', ratio: '2.44:1', textRatio: 9, source: '供应商提供', status: '合格', score: 86, tone: 'sky', updated: '昨天 16:06' },
    { id: 'm23', productId: 'p10', type: '短视频', title: '装餐演示 20s', spec: '1080×1920', ratio: '9:16', textRatio: 4, source: 'AI 生成', status: '合格', score: 90, tone: 'clay', updated: '昨天 16:08' }
  ],
  needs: [
    { id: 'n1', productId: 'p1', type: '主图', label: '主图 · 1:1 白底', spec: '≥1200×1200，白底占比 ≥90%', assetIds: ['m1', 'm2'], score: 94 },
    { id: 'n2', productId: 'p1', type: '场景图', label: '场景图 · 3:4', spec: '生活场景，无水印，文字 ≤20%', assetIds: ['m3', 'm4'], score: 82 },
    { id: 'n3', productId: 'p1', type: '卖点图', label: '卖点图 · 1:1', spec: '3 个核心卖点，文字 ≤20%', assetIds: ['m5'], score: 76 },
    { id: 'n4', productId: 'p1', type: 'A+图', label: 'A+ 模块 · 1464×600', spec: '≥3 个模块，品牌故事 + 参数', assetIds: ['m6'], score: 88 },
    { id: 'n5', productId: 'p1', type: '短视频', label: '短视频 · 15-30s', spec: '1080×1920，有字幕，无水印', assetIds: ['m7'], score: 91 }
  ],
  queueDefaults: [
    { productId: 'p2', at: '今天 09:12', source: '选品池' },
    { productId: 'p10', at: '昨天 16:05', source: '选品池' },
    { productId: 'p6', at: '今天 09:48', source: '选品池' },
    { productId: 'p9', at: '昨天 18:20', source: '选品池' }
  ],
  defaultDecisions: {
    p6: { status: 'approved', reason: '三关全部通过，素材与合规无阻断项', at: '今天 09:58' },
    p9: { status: 'rejected', reason: '评分 4.3 低于准入线 4.5，且五点缺失', at: '昨天 18:42' }
  }
};

/* ---------- 素材来源凭证 / 子图候选 / 兜底 / 内容创作 Mock ---------- */
(function enrichMock() {
  YF_DATA.materials.push({
    id: 'm24', productId: 'p1', type: '场景图', title: '尺寸对比场景 · 兜底生成',
    spec: '1200×1200', ratio: '1:1', textRatio: 0, source: 'AI 生成', status: '待审', score: 68,
    tone: 'sky', updated: '今天 10:02', fallback: true
  });

  const candidateMap = {
    n1: [
      { materialId: 'm1', score: 0.96, dense: 0.94, sparse: 0.97, reason: '白底主图 + 关键词完全匹配' },
      { materialId: 'm2', score: 0.88, dense: 0.86, sparse: 0.9, reason: '同商品白底图' }
    ],
    n2: [
      { materialId: 'm3', score: 0.84, dense: 0.82, sparse: 0.86, reason: '客厅收纳场景' },
      { materialId: 'm4', score: 0.61, dense: 0.6, sparse: 0.63, reason: '促销角标，文字占比过高' }
    ],
    n3: [
      { materialId: 'm5', score: 0.76, dense: 0.74, sparse: 0.79, reason: '三卖点结构，勉强过阈值' }
    ],
    n4: [
      { materialId: 'm6', score: 0.88, dense: 0.86, sparse: 0.91, reason: 'A+ 品牌故事模块' }
    ],
    n5: [
      { materialId: 'm7', score: 0.91, dense: 0.89, sparse: 0.93, reason: '折叠演示视频' }
    ]
  };
  YF_DATA.needs.forEach(function (need) {
    need.candidates = candidateMap[need.id] || [];
    need.recallCount = 14 + (need.id.charCodeAt(1) % 9) * 2;
    need.threshold = 0.75;
  });
  YF_DATA.needs.push({
    id: 'n6', productId: 'p1', type: '场景图', label: '尺寸对比场景 · 1:1',
    spec: '含尺寸标注，文字 ≤20%', assetIds: ['m24'], score: 68,
    fallback: true, fallbackReason: '最佳候选 0.62 < 阈值 0.75，已生成兜底图',
    recallCount: 20, threshold: 0.75,
    candidates: [{ materialId: 'm24', score: 0.62, dense: 0.58, sparse: 0.66, reason: '缺少尺寸标注场景素材' }]
  });

  YF_DATA.materials.forEach(function (material, index) {
    const product = YF_DATA.products.find(function (p) { return p.id === material.productId; });
    let sourceType = 'LOCAL_UPLOAD';
    let sourceRef = 'local://materials/' + material.id + '.jpg';
    let license = '内部素材，待补充授权';
    let verified = true;
    if (material.source === '知虾采集') {
      sourceType = 'SHOPEE_LISTING';
      sourceRef = 'https://shopee.' + (product ? product.site.toLowerCase() : 'sg') + '/product/' + (product ? product.itemid : '') + '/' + material.id;
      license = 'Shopee 商品页展示图（内部选品参考）';
    } else if (material.source === '供应商提供') {
      sourceType = 'SUPPLIER_DELIVERY';
      sourceRef = 'SUP-2026-' + String(100 + index) + ' / ' + material.id.toUpperCase() + '.jpg';
      license = '供应商授权使用（合同附件）';
    } else if (material.source === 'AI 生成') {
      sourceType = 'AI_GENERATED';
      sourceRef = 'image-gen-v2 · seed ' + (1200 + index) + ' · prompt: ' + material.title;
      license = '内部生成，需人工核验';
      verified = false;
    }
    material.provenance = {
      sourceType: sourceType,
      sourceRef: sourceRef,
      license: license,
      hash: 'sha256:' + ('a1b2c3d4e5f6g7h8' + index).slice(0, 16) + '…' + String(index).padStart(2, '0'),
      capturedAt: material.updated,
      verified: verified
    };
  });

  function keyword(term, volume, competition) {
    return { term: term, volume: volume, competition: competition, coverage: true };
  }

  function genericContent(product) {
    const primary = product.keywords.map(function (term, index) {
      return keyword(term, [32000, 12000, 8000][index] || 5200, ['中', '低', '低'][index] || '低');
    });
    const secondary = [
      keyword(product.category + ' essential', 4200, '低'),
      keyword(product.site + ' ' + product.category, 3600, '中'),
      keyword('portable ' + product.keywords[0], 2800, '低'),
      keyword('gift ' + product.keywords[0], 1900, '低')
    ];
    const longTail = [
      keyword(product.keywords[0] + ' for daily use', 980, '低'),
      keyword('best value ' + product.keywords[0], 760, '中'),
      keyword(product.keywords[0] + ' ' + product.site.toLowerCase(), 640, '低'),
      keyword('affordable ' + product.keywords[0], 520, '低')
    ];
    const title = product.id === 'p2'
      ? 'Best ' + product.title
      : product.title + ' for ' + product.site + ' Shoppers';
    const bullets = [
      { text: product.category + ' ESSENTIAL: ' + product.title + ' built for everyday use.', evidenceId: 'ev_spec_' + product.id + '_1' },
      { text: 'EASY TO USE: Ready out of the box with a simple, user-friendly design.', evidenceId: 'ev_spec_' + product.id + '_2' },
      { text: 'COMPACT DESIGN: Fits small spaces without sacrificing usability.', evidenceId: 'ev_spec_' + product.id + '_3' },
      { text: 'DURABLE MATERIALS: Selected for daily wear and easy cleaning.', evidenceId: 'ev_spec_' + product.id + '_4' },
      { text: 'PACKAGE CONTENT: 1 × product, 1 × user manual, 1 × warranty card.', evidenceId: 'ev_spec_' + product.id + '_5' }
    ];
    const claims = bullets.map(function (bullet, index) {
      return {
        id: 'c_' + product.id + '_' + (index + 1),
        text: bullet.text.split(': ').slice(-1)[0],
        evidenceId: bullet.evidenceId,
        sourceType: 'OWN_FACT',
        confidence: 0.9,
        status: 'VERIFIED'
      };
    });
    if (product.id === 'p2') {
      claims.push({
        id: 'c_p2_unverified',
        text: 'Cools continuously for up to 8 hours',
        evidenceId: '',
        sourceType: 'INFERENCE',
        confidence: 0.42,
        status: 'UNVERIFIED'
      });
    }
    return {
      revision: 1,
      updated: '今天 10:05',
      keywords: { primary: primary, secondary: secondary, longTail: longTail },
      draft: {
        title: title,
        bullets: bullets,
        description: product.note + ' Listing 文案由 listing_creative 生成，所有数字需能回溯到 ProductBrief 的 spec_table。',
        searchTerms: product.keywords.join(' ')
      },
      claims: claims,
      lint: [],
      imagePlan: [
        { id: 'ip1', type: '主图', spec: '1:1 白底 1200×1200', needId: '', status: '已有素材' },
        { id: 'ip2', type: '场景图', spec: '3:4 生活场景', needId: '', status: '待确认' },
        { id: 'ip3', type: '卖点图', spec: '1:1 三卖点', needId: '', status: '待确认' },
        { id: 'ip4', type: 'A+图', spec: '1464×600', needId: '', status: '待确认' },
        { id: 'ip5', type: '短视频', spec: '15-30s 9:16', needId: '', status: '待匹配' }
      ],
      route: ['keyword_research', 'listing_creative', 'listing_lint', 'spec_consistency', 'image_plan']
    };
  }

  YF_DATA.content = {};
  YF_DATA.products.forEach(function (product) {
    YF_DATA.content[product.id] = genericContent(product);
  });

  YF_DATA.content.p1 = {
    revision: 2,
    updated: '今天 10:18',
    keywords: {
      primary: [
        keyword('foldable storage box', 49500, '中'),
        keyword('storage box 60l', 18100, '高'),
        keyword('closet organizer box', 12100, '低')
      ],
      secondary: [
        keyword('oxford storage bin', 6600, '低'),
        keyword('collapsible storage', 5400, '中'),
        keyword('blanket storage box', 4100, '低'),
        keyword('fabric storage cube', 3800, '中'),
        keyword('stackable storage box', 3600, '低')
      ],
      longTail: [
        keyword('foldable storage box for blankets', 1900, '低'),
        keyword('60l storage box with handles', 1200, '低'),
        keyword('closet organizer for sweaters', 980, '低'),
        keyword('beige fabric storage bin', 720, '低'),
        keyword('collapsible storage box for dorm', 640, '低'),
        keyword('storage box 60l stackable', 520, '低')
      ]
    },
    draft: {
      title: 'Foldable Storage Box 60L, Oxford Fabric Closet Organizer with Reinforced Handles, Beige',
      bullets: [
        { text: '60L LARGE CAPACITY: Holds up to 4 blankets or 12 sweaters, ideal for closet and dorm storage.', evidenceId: 'ev_spec_capacity' },
        { text: 'FOLDS FLAT IN 3 SECONDS: Tool-free folding design saves space when not in use.', evidenceId: 'ev_spec_fold' },
        { text: 'REINFORCED HANDLES: 0.9 kg lightweight box supports daily carrying without tearing.', evidenceId: 'ev_spec_weight' },
        { text: '600D OXFORD FABRIC: Durable woven shell resists dust and keeps its shape.', evidenceId: 'ev_spec_material' },
        { text: 'STACKABLE DESIGN: Reinforced frame allows two boxes to stack safely.', evidenceId: 'ev_spec_stack' }
      ],
      description: 'A foldable 60L storage box for closets, dorms and small apartments. The 600D Oxford shell and reinforced handles are designed for daily use, while the tool-free fold keeps it easy to store.',
      searchTerms: 'foldable storage box 60l closet organizer oxford fabric collapsible bin beige home storage'
    },
    claims: [
      { id: 'c1', text: 'Holds up to 4 blankets or 12 sweaters', evidenceId: 'ev_spec_capacity', sourceType: 'OWN_FACT', confidence: 0.98, status: 'VERIFIED' },
      { id: 'c2', text: 'Folds flat in 3 seconds without tools', evidenceId: 'ev_spec_fold', sourceType: 'OWN_FACT', confidence: 0.96, status: 'VERIFIED' },
      { id: 'c3', text: 'Weighs 0.9 kg with reinforced handles', evidenceId: 'ev_spec_weight', sourceType: 'OWN_FACT', confidence: 0.97, status: 'VERIFIED' },
      { id: 'c4', text: '600D Oxford fabric shell', evidenceId: 'ev_spec_material', sourceType: 'OWN_FACT', confidence: 0.99, status: 'VERIFIED' },
      { id: 'c5', text: 'Supports two-box stacking', evidenceId: 'ev_spec_stack', sourceType: 'OWN_FACT', confidence: 0.9, status: 'VERIFIED' },
      { id: 'c6', text: 'Water-resistant for outdoor camping', evidenceId: '', sourceType: 'INFERENCE', confidence: 0.42, status: 'UNVERIFIED' },
      { id: 'c7', text: '12-month warranty', evidenceId: 'ev_supplier_warranty', sourceType: 'OWN_FACT', confidence: 0.95, status: 'VERIFIED' }
    ],
    lint: [
      { level: 'WARNING', code: 'KEYWORD_STUFFING', field: 'bullets', message: '核心词 storage box 在五点中出现 3 次，建议 ≤2 次' }
    ],
    imagePlan: [
      { id: 'ip1', type: '主图', spec: '1:1 白底 1200×1200', needId: 'n1', status: '已有素材' },
      { id: 'ip2', type: '场景图', spec: '3:4 客厅收纳场景', needId: 'n2', status: '待确认' },
      { id: 'ip3', type: '卖点图', spec: '1:1 三卖点对比', needId: 'n3', status: '待确认' },
      { id: 'ip4', type: 'A+图', spec: '1464×600 品牌故事', needId: 'n4', status: '待确认' },
      { id: 'ip5', type: '短视频', spec: '15-30s 9:16 折叠演示', needId: 'n5', status: '已有素材' },
      { id: 'ip6', type: '尺寸对比场景', spec: '1:1 含尺寸标注', needId: 'n6', status: '兜底生成' }
    ],
    route: ['keyword_research', 'listing_creative', 'listing_lint', 'spec_consistency', 'image_plan']
  };
})();

/* ---------- 平台规则包与命中记录 ---------- */
YF_DATA.rulePacks = [
  {
    key: 'amazon_us', platform: 'amazon', site: 'US', label: 'Amazon US',
    version: 1, verifiedAt: '2026-08', source: 'demo_rule_pack_public_snapshot', status: 'active',
    rules: [
      { id: 'amazon.us.listing.title.max_length', type: 'max_length', value: '200', statement: '标题不超过 200 字符，建议控制在 150 字符以内', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.bullets.count', type: 'count', value: '5', statement: '五点描述固定 5 条', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.bullet.max_length', type: 'max_length', value: '500', statement: '每条五点不超过 500 字符', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.search_terms.max_bytes', type: 'max_bytes', value: '250', statement: '后台 Search Terms 不超过 250 字节', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.forbidden_promo_words', type: 'forbidden', value: 'best,#1,sale,free shipping,guaranteed,limited time', statement: '标题/五点/描述禁止促销词和绝对化用语', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.claims.absolute', type: 'forbidden', value: '100% waterproof,FDA approved,cures,prevents mold', statement: '没有证据不得使用绝对化或医疗/安全功效声明', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.main_image.white_background', type: 'image', value: 'white_background', statement: '主图必须纯白底，商品主体占画面 85% 左右', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.main_image.min_size', type: 'image', value: '1000x1000', statement: '主图短边不低于 1000 像素', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.category.home_storage.gating', type: 'gating', value: 'none', statement: '演示类目不涉及 gating；真实类目以卖家后台为准', verifiedAt: '2026-08', version: 1 },
      { id: 'amazon.us.listing.prop65', type: 'disclosure', value: 'if_applicable', statement: '如含 Prop 65 清单物质，需展示警告；无适用物质则不生成', verifiedAt: '2026-08', version: 1 }
    ]
  },
  {
    key: 'tiktok_us', platform: 'tiktok_shop', site: 'US', label: 'TikTok Shop US',
    version: 1, verifiedAt: '2026-08', source: 'demo_rule_pack_public_snapshot', status: 'active',
    rules: [
      { id: 'tiktok.us.listing.title.max_length', type: 'max_length', value: '255', statement: '商品标题不超过 255 字符', verifiedAt: '2026-08', version: 1 },
      { id: 'tiktok.us.listing.description.max_length', type: 'max_length', value: '5000', statement: '商品描述不超过 5000 字符', verifiedAt: '2026-08', version: 1 },
      { id: 'tiktok.us.listing.bullets.count', type: 'count', value: '5', statement: '卖点建议固定 5 条', verifiedAt: '2026-08', version: 1 },
      { id: 'tiktok.us.listing.forbidden_promo_words', type: 'forbidden', value: 'best,#1,free gift,guaranteed', statement: '禁止促销词和绝对化用语', verifiedAt: '2026-08', version: 1 },
      { id: 'tiktok.us.listing.main_image.min_size', type: 'image', value: '800x800', statement: '主图短边不低于 800 像素', verifiedAt: '2026-08', version: 1 },
      { id: 'tiktok.us.category.gating', type: 'gating', value: 'none', statement: '演示类目不涉及 gating', verifiedAt: '2026-08', version: 1 }
    ]
  },
  {
    key: 'shopee_sg', platform: 'shopee', site: 'SG', label: 'Shopee SG',
    version: 0, verifiedAt: '—', source: '待接入知虾 / 官方规则包', status: 'pending', rules: []
  }
];

YF_DATA.ruleHits = [
  { id: 'hit1', productId: 'p2', product: 'Portable Neck Fan 4000mAh', ruleId: 'amazon.us.listing.forbidden_promo_words', rule: '禁用词 best', result: 'ERROR', stage: '上架合规', at: '今天 10:12', detail: '标题命中 best' },
  { id: 'hit2', productId: 'p4', product: 'Pet Hair Remover Roller', ruleId: 'amazon.us.listing.search_terms.max_bytes', rule: 'Search Terms ≤ 250 字节', result: 'ERROR', stage: '上架合规', at: '今天 09:48', detail: '实际 260 字节' },
  { id: 'hit3', productId: 'p1', product: 'Foldable Storage Box 60L', ruleId: 'amazon.us.listing.main_image.min_size', rule: '主图短边 ≥ 1000px', result: 'PASS', stage: '素材合格', at: '今天 09:32', detail: '1200×1200，通过' },
  { id: 'hit4', productId: 'p9', product: 'Foldable Laundry Basket 50L', ruleId: 'amazon.us.listing.bullets.count', rule: '五点固定 5 条', result: 'ERROR', stage: '上架合规', at: '昨天 18:22', detail: '实际 3 条' },
  { id: 'hit5', productId: 'p1', product: 'Foldable Storage Box 60L', ruleId: 'amazon.us.listing.main_image.white_background', rule: '主图纯白底', result: 'PASS', stage: '素材合格', at: '今天 09:20', detail: '白底占比 96%' }
];

const YF_KEYS = {
  queue: 'yf_selection_queue',
  decisions: 'yf_qual_decisions',
  assetStatus: 'yf_asset_status',
  activeProduct: 'yf_active_product'
};

function yfRead(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (error) {
    return fallback;
  }
}

function yfWrite(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch (error) { /* 忽略隐私模式写入失败 */ }
}

function yfNowLabel() {
  const now = new Date();
  const hh = String(now.getHours()).padStart(2, '0');
  const mm = String(now.getMinutes()).padStart(2, '0');
  return '今天 ' + hh + ':' + mm;
}

const YF_STORE = {
  getProduct: function (id) {
    return (YF_DATA.products || [])
      .concat(YF_DATA.realProducts || [])
      .concat(YF_DATA.incoming || [])
      .find(function (p) { return p.id === id; });
  },
  getQueue: function () {
    const stored = yfRead(YF_KEYS.queue, []);
    const seen = {};
    const merged = [];
    stored.forEach(function (entry) {
      if (!seen[entry.productId]) { seen[entry.productId] = true; merged.push(entry); }
    });
    YF_DATA.queueDefaults.forEach(function (entry) {
      if (!seen[entry.productId]) { seen[entry.productId] = true; merged.push(entry); }
    });
    return merged;
  },
  enqueue: function (productIds) {
    const stored = yfRead(YF_KEYS.queue, []);
    const existing = {};
    this.getQueue().forEach(function (entry) { existing[entry.productId] = true; });
    let added = 0;
    productIds.forEach(function (id) {
      if (existing[id]) return;
      existing[id] = true;
      stored.unshift({ productId: id, at: yfNowLabel(), source: '选品池' });
      added += 1;
    });
    yfWrite(YF_KEYS.queue, stored);
    return added;
  },
  getDecisions: function () {
    return Object.assign({}, YF_DATA.defaultDecisions, yfRead(YF_KEYS.decisions, {}));
  },
  setDecision: function (productId, decision) {
    const stored = yfRead(YF_KEYS.decisions, {});
    stored[productId] = decision;
    yfWrite(YF_KEYS.decisions, stored);
  },
  getAssetStatusMap: function () {
    return yfRead(YF_KEYS.assetStatus, {});
  },
  effectiveStatus: function (material) {
    const map = this.getAssetStatusMap();
    return map[material.id] || material.status;
  },
  setAssetStatus: function (materialId, status) {
    const map = this.getAssetStatusMap();
    map[materialId] = status;
    yfWrite(YF_KEYS.assetStatus, map);
  },
  getActiveProductId: function () {
    return yfRead(YF_KEYS.activeProduct, 'p1');
  },
  setActiveProductId: function (productId) {
    yfWrite(YF_KEYS.activeProduct, productId);
  }
};

window.YF_DATA = YF_DATA;
window.YF_STORE = YF_STORE;

/** Amazon 上架页的常量与类型：与渲染解耦，便于单测和复用。 */

export type AmazonView = 'package' | 'inventory' | 'history';

export type FormState = {
  product_name: string;
  category: string;
  brand: string;
  target_price: number;
  target_user: string;
  usage_scenarios: string[];
  selling_points: string[];
  specs: Record<string, string>;
  keywords: string[];
  competitor_titles: string[];
  reviews: any[];
  ads: Record<string, number>;
  gtin: string;
  manufacturer: string;
  country_of_origin: string;
  certification: string;
};

export const REVIEW_TEMPLATE =
  'rating,title,body\n5,Great,Holds all my blankets\n2,Flimsy,The sides cave in\n1,Damaged,Corner was cracked\n';
export const ADS_TEMPLATE =
  'impressions,clicks,orders,spend,sales\n60000,480,24,120,719.76\n60000,480,24,120,719.76\n';
export const INVENTORY_TEMPLATE =
  'sku,on_hand,inbound,units_sold_30d,lead_time_days,safety_days,moq,pack_size\nBOX-60L,100,50,900,20,10,100,50\n';

export const IMAGE_SOURCE_LABEL: Record<string, string> = {
  taobao: '淘宝',
  douyin: '抖音',
  '1688': '1688',
  priceza: 'Priceza',
  supplier: '供应商',
  upload: '本地上传',
  other: '其他',
};

export const AMAZON_CATEGORIES = [
  'Home & Kitchen > Storage & Organization',
  'Home & Kitchen > Furniture',
  'Home & Kitchen > Kitchen & Dining',
  'Electronics > Accessories & Supplies',
  'Pet Supplies > Dogs',
  'Beauty & Personal Care',
  'Sports & Outdoors',
  'Tools & Home Improvement',
];

export const THB_TO_USD = 0.028;

export const CATEGORY_MAP: Record<string, string> = {
  家居收纳: 'Home & Kitchen > Storage & Organization',
  家居家具: 'Home & Kitchen > Furniture',
  厨房用品: 'Home & Kitchen > Kitchen & Dining',
  消费电子: 'Electronics > Accessories & Supplies',
  宠物用品: 'Pet Supplies > Dogs',
  小家电: 'Home & Kitchen > Kitchen & Dining',
};

/** 任务/方案里的类目映射成 Amazon 类目路径；映射不到返回空串走兜底。 */
export function taskAmazonCategory(brief: any, task: any): string {
  const direct = CATEGORY_MAP[String(brief?.category || '')];
  if (direct) return direct;
  const fallback = String(task?.category || '').toLowerCase();
  if (fallback === 'home') return 'Home & Kitchen > Storage & Organization';
  return '';
}

export const FALLBACK: FormState = {
  product_name: 'Self-Cleaning Slicker Brush for Dogs',
  category: 'Pet Supplies > Dogs',
  brand: 'PawCare',
  target_price: 24.99,
  target_user: 'dog owners with double-coated and long-haired breeds',
  usage_scenarios: ['daily grooming', 'shedding season', 'home cleanup'],
  selling_points: [
    'SELF-CLEANING: push the button and the bristles retract for easy hair removal',
    'REMOVES LOOSE FUR: fine bent bristles catch shedding hair before it reaches furniture',
    'GENTLE ON SKIN: rounded tips glide over the coat without scratching',
    'NON-SLIP HANDLE: ergonomic rubber grip keeps the brush steady during grooming',
    'WORKS ON ALL COAT TYPES: short, medium, and long hair for dogs and cats',
  ],
  specs: {
    'Bristle type': 'Fine bent wire',
    Handle: 'Non-slip rubber',
    Weight: '180g',
    Size: '19 x 7 cm',
    'Coat types': 'Short, medium, long',
  },
  keywords: [
    'dog brush',
    'slicker brush for dogs',
    'pet grooming brush',
    'deshedding brush',
    'dog hair remover',
    'cat brush',
    'self cleaning slicker brush',
    'puppy brush',
    'grooming tool for dogs',
    'pet supplies',
  ],
  competitor_titles: [],
  reviews: [],
  ads: { impressions: 120000, clicks: 960, orders: 48, spend: 240, sales: 1439.52 },
  gtin: '',
  manufacturer: 'PawCare',
  country_of_origin: 'China',
  certification: 'CE',
};

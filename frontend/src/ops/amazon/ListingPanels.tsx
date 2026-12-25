import { Empty, Tag } from 'antd'
import type { ReactNode } from 'react'
import { sample } from './listingReview'

type Check = [string, boolean, string]
export function CompliancePanel({demo,checks,children}:{demo:boolean;checks:Check[];children:ReactNode}) {
  const rows=demo?[
    ['标题与关键词','检查标题长度、搜索词字节数与待补内容'],
    ['五点卖点与描述','核对五条卖点、完整描述和有效文案'],
    ['图片与素材','核对素材审批、版本绑定和图片要求'],
    ['事实与证据','核对商品声明与支持证据'],
    ['禁用词与侵权初筛','核对平台规则与任务中的 IP 初筛记录'],
    ['人工终审','确认当前版本 G4 审批与导出权限'],
  ]:checks.map(([name,,reason])=>[name,reason])
  return <section className="listing-panel">
    <header className="listing-panel-head"><div><h2>上架前，逐项确认</h2><p>{demo?'了解六项检查及所需材料。当前展示为模拟样例。':'检查结果对应当前任务版本，处理后请刷新复核。'}</p></div>
    <Tag color={demo?'blue':checks.length===6&&checks.every(c=>c[1])?'green':'orange'}>{demo?'演示检查清单':checks.filter(c=>c[1]).length+'/6 项通过'}</Tag></header>
    {demo?<><div className="listing-notice">样例没有真实审批与证据记录，以下项目均未执行，不作为上架许可。</div>
      <div className="listing-check-grid">{rows.map(([name,reason])=><article key={name}><Tag>未执行</Tag><h3>{name}</h3><p>{reason}</p><small>需选择真实商品任务后检查</small></article>)}</div></>:children}
    <footer className="listing-panel-foot">检查文案与素材 → 处理风险 → G4 人工终审 → 导出当前版本数据包</footer>
  </section>
}
export function PackagePanel({demo,listing,assets,taskId,revision,ready,children}:{demo:boolean;listing?:Record<string,any>;assets:{src:string;video:boolean;id:string}[];taskId:string;revision?:number;ready:boolean;children:ReactNode}) {
 const data=demo?sample:listing
 return <section className="listing-panel">
   <header className="listing-panel-head"><div><h2>商品交付清单</h2><p>{demo?'HomeNest 60L · Amazon 美国站 · 英文样例':taskId+' · 内容版本 '+(revision??'待生成')}</p></div><Tag color={demo?'blue':ready?'green':'orange'}>{demo?'模拟数据包':ready?'可进入导出':'等待终审'}</Tag></header>
   <div className="listing-package-grid"><div>
    <h3>Listing 文案</h3>{data?<dl className="listing-fields">
    <div><dt>商品标题</dt><dd>{data.title||'待补充'}</dd></div>
    <div><dt>五点卖点</dt><dd><ol>{(data.bullet_points||[]).map((v:string,i:number)=><li key={i}>{v}</li>)}</ol></dd></div>
    <div><dt>商品描述</dt><dd>{data.description||'待补充'}</dd></div>
    <div><dt>搜索关键词</dt><dd>{data.search_terms||'待补充'}</dd></div>
    <div><dt>A+ 内容大纲</dt><dd>{(data.a_plus_outline||[]).join(' / ')||'待补充'}</dd></div>
    </dl>:<Empty description="当前任务尚未生成 Listing"/>}
   </div><aside><h3>素材与交付说明</h3>
   {demo?<><p>4 个商品示意视角和 1 段演示视频用于页面预览。</p><Tag>示意素材未打包</Tag></>:<><p>{assets.length} 项已审批素材</p>{assets.length?<ul>{assets.map(a=><li key={a.id}><a href={a.src} target="_blank" rel="noreferrer">{a.video?'视频':'图片'} · {a.id}</a></li>)}</ul>:<p>暂无本版已确认素材</p>}</>}
   <hr/><h4>使用范围</h4><p>{demo?'下载的 JSON 包含模拟文案，用于演示与字段对照。':'导出操作仍需服务端校验最新版本和人工终审许可。'}</p><p>数据包不会自动发布商品。平台上传与最终审核需另行完成。</p></aside></div>
   <div className="listing-package-actions">{children}</div>
 </section>
}

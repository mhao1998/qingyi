import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Alert, Button, Empty, Segmented, Space, Spin, Tabs, Tag } from 'antd'
import { DesktopOutlined, FullscreenOutlined, MobileOutlined, ReloadOutlined, ShoppingCartOutlined } from '@ant-design/icons'
import { api } from '../../api/client'
import type { TaskStateResponse } from '../../types'
import { BoxArt } from './BoxArt'
import { inspect, mediaFor, sample, type Materials } from './listingReview'
import { download } from './helpers'
import './storefront.css'
import { CompliancePanel, PackagePanel } from './ListingPanels'

type Bundle = { task: TaskStateResponse; media: Materials }
const views = ['主图','场景','尺寸','细节']

export function BuyerView({bundle, mobile, onBroken}:{bundle?:Bundle;mobile:boolean;onBroken:()=>void}) {
  const [selected,setSelected]=useState(0)
  const [cart,setCart]=useState('')
  const [qty,setQty]=useState('1')
  const demo=!bundle
  const state=bundle?.task.state
  const draft=state?.listing_draft
  const brief=state?.product_brief||{}
  const product=demo?sample:{
    ...draft, spec_table:brief.spec_table||{}, price:brief.target_price,
    category:brief.category, brand:brief.brand||brief.spec_table?.brand,
  }
  const assets=bundle?mediaFor(bundle.media):[]
  const current=assets[selected]||assets[0]
  const price=Number(product.price)
  const usd=demo||product.locale==='en-US'
  const priceText=price>0?(usd?'$':'目标价 ')+price.toFixed(2):'价格待确认'
  const slides=demo?views:assets.map((a,i)=>a.video?'视频':'图片 '+(i+1))
  const bullets:string[]=product.bullet_points||[]
  const outline:string[]=product.a_plus_outline||[]
  return <div className={'shop-sheet'+(mobile?' mobile':'')}>
    <div className="shop-crumb">{product.category || '商品详情'}　 /　{product.locale} <span>{demo?'模拟商品 · 示意图':'任务预览 · 未发布'}</span></div>
    <div className="shop-main">
      <div className="shop-gallery">
        <div className="shop-image">
          {demo?selected===4?<video src="/homenest.mp4" aria-label="模拟商品展示视频" autoPlay muted controls playsInline/>:<BoxArt view={selected}/>:!current?<Empty description="暂无已确认的商品图片"/>:
          current.video?<video key={current.src} controls preload="metadata" src={current.src} onError={onBroken}/>:
          <img key={current.src} alt={product.title} src={current.src} onError={onBroken}/>}
        </div>
        <div className="shop-thumbs">{slides.map((name,i)=>
          <button key={i} title={name} aria-label={name} aria-pressed={selected===i} onClick={()=>{setSelected(i)}}>
            {demo?<BoxArt view={i}/>:assets[i].video?'▶ 视频':<img src={assets[i].src} alt={name} onError={onBroken}/>}
          </button>)}
          {demo&&<button className="shop-play" aria-pressed={selected===4} onClick={()=>setSelected(4)}>▶ 视频</button>}
        </div>
      </div>
      <div className="shop-copy">
        <div className="shop-brand">{product.brand||'品牌待确认'}</div>
        <h1>{product.title}</h1>
        <div className="shop-price">{priceText}</div>
        <h3>About this item</h3>
        <ul>{bullets.map((b,i)=><li key={i}>{b}</li>)}</ul>
      </div>
      <div className="shop-order">
        <strong>{priceText}</strong>
        <p>{demo?'Free delivery · 3–5 days':'配送时效待确认'}</p>
        <b>{demo?'In stock · 128':'库存待确认'}</b>
        <label>Qty <select aria-label="数量" value={qty} onChange={e=>{setQty(e.target.value);setCart('')}}>
          {[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}
        </select></label>
        <button onClick={()=>setCart('模拟购物车 · '+qty+' 件')}><ShoppingCartOutlined/> Add to Cart</button>
        <button onClick={()=>setCart('模拟结算 · '+qty+' 件'+(price>0&&usd?' · $'+(price*Number(qty)).toFixed(2):''))}>Buy Now</button>
        <small role="status">{cart||'仅模拟购买，不下单、不扣款'}</small>
      </div>
    </div>
    <div className="shop-detail">
      <h2>Product description</h2>
      <p>{product.description||'商品描述待补充'}</p>
      <div className="shop-feature">
        {demo?<BoxArt view={1}/>:assets.find(a=>!a.video)&&<img src={assets.find(a=>!a.video)?.src} alt="商品展示"/>}
        <div><small>{demo?'HOMENEST　/　60 L':'A+ 内容大纲'}</small>
          <h2>{outline[0]||'A+ 图文待补充'}</h2>
          {outline.slice(1).map((s,i)=><p key={i}>{s}</p>)}
        </div>
      </div>
      <h2>Product information</h2>
      <dl>{Object.entries(product.spec_table).map(([k,v])=><div key={k}><dt>{k}</dt><dd>{String(v)}</dd></div>)}</dl>
      {!Object.keys(product.spec_table).length&&<p>暂未提供规格</p>}
    </div>
  </div>
}

export default function ListingStudio({taskId,workbench}:{taskId:string;workbench:ReactNode}) {
  const [advanced,setAdvanced]=useState(false)
  const [tab,setTab]=useState('view')
  const [mobile,setMobile]=useState(false)
  const [full,setFull]=useState(false)
  const [bundle,setBundle]=useState<Bundle>()
  const [error,setError]=useState('')
  const [broken,setBroken]=useState(false)
  const [published,setPublished]=useState(false)
  const [refresh,setRefresh]=useState(0)
  const [busy,setBusy]=useState(false)
  const demo=!taskId
  const reload=()=>{setBundle(undefined);setPublished(false);setError('');setBroken(false);setRefresh(v=>v+1)}
  async function read(){
    const [task,media]=await Promise.all([api.getState(taskId),api.getTaskMaterials(taskId)])
    if(task.task_id!==taskId||media.task_id!==taskId)throw Error('任务不一致')
    return {task,media}
  }
  useEffect(()=>{
    if(!taskId)return
    let active=true
    read().then(v=>{if(active)setBundle(v)}).catch(()=>{if(active)setError('暂时无法读取任务或素材，请刷新重试。')})
    return ()=>{active=false}
  },[taskId,refresh])
  useEffect(()=>{
    if(!full)return
    const key=(e:KeyboardEvent)=>{if(e.key==='Escape')setFull(false)}
    window.addEventListener('keydown',key)
    return ()=>window.removeEventListener('keydown',key)
  },[full])
  const draft=bundle?.task.state.listing_draft
  const checks=bundle?inspect(bundle.task,bundle.media):[]
  if(broken&&checks.length)checks[2]=['图片与素材',false,'素材文件加载失败，请核对原文件']
  const ready=!error&&!!bundle&&checks.every(c=>c[1])
  async function simulate(){
    if(demo){setPublished(true);return}
    if(!ready||busy)return
    setBusy(true)
    try{
      const latest=await read()
      const same=latest.task.state.content_revision===bundle?.task.state.content_revision
      setBundle(latest)
      if(same&&inspect(latest.task,latest.media).every(c=>c[1]))setPublished(true)
      else { setFull(false); setTab('checks') }
    }catch{setError('未能复核最新版本，模拟上架已停止。请刷新。')}
    finally{setBusy(false)}
  }
  const controls=<Space wrap>
    <Segmented value={mobile?'phone':'desktop'} onChange={v=>setMobile(v==='phone')} options={[
      {value:'desktop',icon:<DesktopOutlined/>,label:'桌面'},{value:'phone',icon:<MobileOutlined/>,label:'手机'},
    ]}/>
    <Button icon={<FullscreenOutlined/>} onClick={()=>setFull(!full)}>{full?'退出全屏':'全屏展示'}</Button>
  </Space>
  const view=error?<Alert type="error" message={error}/>:!demo&&!bundle?<Spin/>:!demo&&!draft?
    <Empty description="当前任务尚未生成 Listing，请先完成商品方案确认"><Link to={'/tasks/'+taskId}>返回任务</Link></Empty>:
    <BuyerView key={refresh+'-'+draft?.content_revision} bundle={bundle} mobile={mobile} onBroken={()=>setBroken(true)}/>
  const status=demo?'模拟样例 · 不代表实际审核':ready?'符合上架条件':'尚未符合上架条件'
  const report=demo?<Alert type="info" message="样例仅展示商品效果，没有真实审批记录。请从内容创作选择任务查看实际检查结果。"/>:
    <div className="shop-report">{checks.map(([name,ok,reason],i)=><div key={name}>
      <Tag color={ok?'green':'orange'}>{ok?'通过':'待处理'}</Tag>
      <div><b>{name}</b><p>{reason}</p></div>
      <Link to={i===2?'/materials/task?task='+taskId:i<4?'/content?task='+taskId:'/tasks/'+taskId}>{i===2?'查看素材':i<4?'查看文案':'查看审核'} →</Link>
    </div>)}{!checks.length&&view}</div>
  const samplePackage=<div>
    <Alert type="info" showIcon message="HomeNest 60L · 模拟商品数据包" description="仅供演示，未经过真实审批。独立制作工具使用自己的输入，不会覆盖当前样例。"/>
    <Space wrap style={{marginBlock:16}}>
      <Button onClick={()=>download('HomeNest-demo.json',JSON.stringify({demo:true,listing:sample},null,2),'application/json')}>下载样例 JSON</Button>
      <Button onClick={()=>setAdvanced(!advanced)}>{advanced?'收起独立工具':'打开独立上架包制作工具'}</Button>
    </Space>
    {advanced&&workbench}
  </div>
  const actions=<Space wrap>
    <Tag color={demo?'blue':ready?'green':'orange'}>{status}</Tag>
    {published&&(demo||ready)&&<Tag color="green">已模拟上架 · 未发布到平台</Tag>}
    <Button type="primary" loading={busy} disabled={(!demo&&!ready)||published||!!error} onClick={simulate}>模拟上架</Button>
  </Space>
  return <div className={'listing-studio'+(full?' shop-full':'')}>
    <div className="shop-toolbar">
      {full?controls:<Space wrap><strong>Amazon 上架</strong>
        {taskId?<><Link to={'/content?task='+taskId}>编辑文案</Link><Link to="/amazon">查看样例</Link>
          <Button disabled={busy} icon={<ReloadOutlined/>} onClick={reload}>刷新</Button></>:<Link to="/content">选择商品任务 →</Link>}
      </Space>}
      {actions}
    </div>
    <Tabs className={full?'shop-expanded':''} activeKey={tab} onChange={setTab} items={[
      {key:'view',label:'商品详情预览',children:<>{!full&&<div className="shop-tools">{controls}</div>}{view}</>},
      {key:'checks',label:'上架合规检查'+(bundle?' · '+checks.filter(c=>c[1]).length+'/6':''),children:<CompliancePanel demo={demo} checks={checks}>{report}</CompliancePanel>},
      {key:'package',label:'上架数据包',children:<PackagePanel demo={demo} listing={draft} assets={bundle?mediaFor(bundle.media):[]} taskId={taskId} revision={draft?.content_revision} ready={ready}>{demo?samplePackage:ready?workbench:
        <Alert type="warning" showIcon message="当前版本尚未获得导出许可" description="请核对上架检查并完成 G4 人工终审，再刷新本页。预览与模拟操作不会改变审核状态。" action={<Link to={'/tasks/'+taskId}>查看任务</Link>}/>}</PackagePanel>},
    ]}/>
  </div>
}

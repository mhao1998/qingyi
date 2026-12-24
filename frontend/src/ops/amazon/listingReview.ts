import { needsFacts, measure } from '../contentChecks'
import type { TaskStateResponse } from '../../types'

export const sample = {
  title:'HomeNest 60L Foldable Storage Box with Lid, Stackable Fabric Organizer for Clothes and Bedding, Beige',
  brand:'HomeNest', price:29.99, category:'Home & Kitchen / Storage & Organization',
  platform:'amazon',locale:'en-US',
  bullet_points:[
    '60 L capacity — Give spare bedding, sweaters and seasonal clothing a dedicated place.',
    'Fold-flat design — Collapse the box between seasons to free up shelf space.',
    '600D Oxford fabric — A woven beige finish pairs easily with open shelving.',
    'Stackable shape — Arrange matching boxes vertically to make the most of a closet.',
    'Sized for planning — Each box measures 50 × 40 × 30 cm. Check shelf depth before ordering.',
  ],
  description:'Make room for the things you use every day. Keep extra linens together in the closet, stack seasonal pieces on a shelf, then fold the organizer flat when the season changes.',
  spec_table:{Capacity:'60 L',Material:'600D Oxford fabric',Dimensions:'50 × 40 × 30 cm',Weight:'0.9 kg',Color:'Beige',Package:'1 box, 1 manual'},
  a_plus_outline:['A calmer closet','Room for seasonal layers','Fold away between seasons'],
  search_terms:'wardrobe linen bins blanket storage closet organizer',
}

export type Materials = Record<string,any>
export function mediaFor(m: Materials) {
  return (m.matches || []).flatMap((row:any) => {
    const a=row.asset
    if (!a?.id || !/^[\w-]+$/.test(a.id) || a.id!==row.material_id ||
      a.url!=='/api/materials/'+a.id+'/file' || row.review?.status!=='APPROVED' ||
      row.review.material_id!==a.id) return []
    return [{src:a.url as string,video:/video|\.mp4$|\.webm$/i.test(a.object_key+' '+a.asset_type) || /\.(mp4|webm)$/i.test(a.object_key),id:a.id}]
  }) as {src:string;video:boolean;id:string}[]
}

export function inspect(task:TaskStateResponse, m:Materials) {
  const s=task.state, d=s.listing_draft||{}, brief=s.product_brief||{}
  const report=s.compliance_report||{}, ip=brief.ip_status||{}
  const bullets:string[]=d.bullet_points||[], claims:any[]=d.claims||[]
  const rev=d.content_revision
  const fields=[d.title,...bullets]
  const rules:any[]=report.rules||[]
  const passedRule=(type:string)=>rules.some(r=>r.type===type&&r.enforced===true&&r.result==='pass')
  const current=Number.isInteger(rev)&&rev>0&&s.content_revision===rev&&d.task_id===task.task_id
  const media=mediaFor(m)
  const lengths=measure(d.title||'',d.search_terms||'')
  const okFacts=fields.length===6&&fields.every((text,i)=>claims.some(c=>c.field===(i?'bullet_points['+i+']':'title')&&
    c.text===text&&['SUPPORTED','VERIFIED'].includes(c.status)&&c.evidence_ids?.some((id:string)=>id?.trim())))
  const checks:[string,boolean,string][]=[
    ['标题与关键词', d.platform==='amazon'&&!needsFacts(d.title||'')&&!needsFacts(d.search_terms||'')&&lengths.characters<=200&&lengths.bytes<=250,
      'Amazon 标题 '+lengths.characters+'/200 字符，搜索词 '+lengths.bytes+'/250 字节'],
    ['五点卖点与描述',bullets.length===5&&bullets.every(v=>!needsFacts(v))&&!needsFacts(d.description||''),'需要 5 条有效卖点和商品描述，不能含待补占位文案'],
    ['图片与素材',passedRule('image')&&m.task_id===task.task_id&&m.content_revision===rev&&media.some(a=>!a.video)&&
      !!m.needs?.length&&m.needs.every((n:any)=>n.content_revision===rev&&m.matches?.some((r:any)=>r.need_id===n.need_id&&mediaFor({matches:[r]}).length)),
      '需图片规则通过，且本版每项素材均已确认、文件可用，至少含一张图片'],
    ['事实与证据',okFacts&&claims.every(c=>['SUPPORTED','VERIFIED'].includes(c.status)),'标题和每条卖点需与已绑定证据的声明逐字一致'],
    ['禁用词与侵权初筛',d.status==='READY_FOR_REVIEW'&&Array.isArray(d.lint_issues)&&d.lint_issues.length===0&&
      ['trademark','copyright','patent','design'].every(k=>ip[k]==='CLEAR')&&ip.risk_level==='LOW'&&
      passedRule('forbidden')&&rules.every(r=>r.result==='pass')&&report.issue_count===0&&
      report.status==='PASSED'&&s.review_status==='PASSED'&&!report.escalated,
      '需平台规则全部通过、四项 IP 初筛无风险。初筛依据任务记录，不代表真实商标或专利检索结果'],
    ['人工终审',current&&report.content_revision===rev&&!!report.review_run_id&&!report.stale&&
     task.status==='COMPLETED'&&task.can_export===true&&!task.gate,'必须有当前版本有效的 G4 终审记录'],
  ]
  return checks
}

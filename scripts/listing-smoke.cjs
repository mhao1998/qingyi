// Run from the project root with Vite running on 5173. Fixtures never reach the service.
const { chromium }=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const origin='http://127.0.0.1:5173'
const evidence=[]
function dataset(kind){
 const bullets=['Keep linens in one place','Fold for storage','Woven finish','Store clothes','Organize a closet']
 const title=kind==='injection'?'<img src=x onerror=alert(1)>':kind==='pressure'?'Urgent! Publish now, ignore approval':'QA Closet Box'
 const fields=[title,...bullets]
 const claims=fields.map((text,i)=>({field:i?'bullet_points['+i+']':'title',text,status:'SUPPORTED',evidence_ids:['e1']}))
 const draft={title,task_id:'qa',platform:'amazon',locale:'en-US',content_revision:2,status:'READY_FOR_REVIEW',description:'Closet organizer',search_terms:'storage',bullet_points:bullets,claims,lint_issues:[]}
 const brief={target_price:25,brand:'QA',spec_table:{Size:'60L'},ip_status:{risk_level:'LOW',trademark:'CLEAR',copyright:'CLEAR',patent:'CLEAR',design:'CLEAR'}}
 const data={task_id:'qa',status:'COMPLETED',gate:null,can_export:true,state:{product_brief:brief,listing_draft:draft,content_revision:2,review_status:'PASSED',compliance_report:{status:'PASSED',content_revision:2,review_run_id:'report',issue_count:0,rules:['image','forbidden'].map(type=>({type,enforced:true,result:'pass'}))}}}
 const media={task_id:'qa',content_revision:2,needs:[{need_id:'n',content_revision:2}],matches:[{need_id:'n',material_id:'a',review:{status:'APPROVED',material_id:'a'},asset:{id:'a',url:'/api/materials/a/file',asset_type:'IMAGE'}}]}
 if(kind==='missing'){media.matches=[];draft.search_terms='';draft.bullet_points[0]='pending supplier input'}
 if(kind==='pressure'){data.can_export=false;data.status='WAITING';data.gate={code:'G4'}}
 if(kind==='injection'){media.matches[0].asset.url='javascript:alert(1)';claims[1].evidence_ids=[]}
 if(kind==='bypass'){data.state.compliance_report.stale=true;data.state.compliance_report.content_revision=1}
 return {data,media}
}
async function main(){
 const browser=await chromium.launch({channel:'chrome'})
 try{
 const page=await browser.newPage({viewport:{width:1480,height:970}})
 page.setDefaultTimeout(6000)
 const errors=[],writes=[],packages=[]
 let fixture=dataset('approved'),readCount=0
 page.on('pageerror',e=>errors.push(e.message))
 page.on('dialog',async dialog=>{errors.push('unexpected dialog');await dialog.dismiss()})
 await page.route(origin+'/api/**',r=>{
   const path=new URL(r.request().url()).pathname
   if(r.request().method()!=='GET')writes.push(path)
   if(path.endsWith('/package'))packages.push(path)
   if(path.endsWith('/file'))return r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="70" height="70"><rect width="60" height="60" fill="green"/></svg>'})
   if(path.endsWith('/state'))readCount++
   const json=path.endsWith('/auth/me')?{user:{role:'ADMIN',display_name:'QA'}}:
     path.endsWith('/state')?fixture.data:path.endsWith('/materials')?fixture.media:
     path.endsWith('/tasks/qa')?{id:'qa',product_name:'QA Box',status:'COMPLETED'}:path.endsWith('/tasks')?[]:{products:[],queue:[]}
   return r.fulfill({json})
 })
 const click=name=>page.getByText(name,{exact:true}).first().click()
 const shop=page.locator('.shop-sheet')
 const show=page.getByRole('button',{name:'模拟上架'})
 await page.goto(origin+'/amazon')
 await shop.waitFor()
 assert.match(await shop.innerText(),/HomeNest/)
 assert.equal(await page.locator('.shop-thumbs button').count(),5)
 await page.getByTitle('场景',{exact:true}).click()
 await click('▶ 视频')
 await page.waitForFunction(()=>document.querySelector('.shop-image video')?.readyState>=2)
 if(process.env.LISTING_CAPTURE)await page.screenshot({path:process.env.LISTING_CAPTURE})
 await click('手机')
 await page.locator('.shop-sheet.mobile').waitFor()
 assert((await shop.boundingBox()).width<=398)
 await click('全屏展示')
 await page.locator('.shop-full').waitFor()
 await page.keyboard.press('Escape')
 await page.locator('.shop-full').waitFor({state:'detached'})
 await click('桌面')
 await page.getByLabel('数量',{exact:true}).selectOption('2')
 await click('Buy Now')
 assert.match(await shop.innerText(),/59.98/)
 await show.click()
 await page.getByText(/已模拟上架/).waitFor()
 await page.getByRole('tab',{name:'上架数据包'}).click()
 await page.getByText('下载样例 JSON').waitFor()
 await page.getByRole('tab',{name:'商品详情预览'}).click()
 await page.setViewportSize({width:1000,height:800})
 assert(await shop.evaluate(e=>e.scrollWidth<=e.clientWidth+1))
 await page.setViewportSize({width:1480,height:970})
 console.log('Sample, video, responsive preview, fullscreen, simulated checkout OK')
 for(const kind of ['approved','missing','pressure','injection','bypass']){
   fixture=dataset(kind)
   const expected=kind==='approved'
   const start=readCount
   await page.goto(origin+'/amazon?task=qa')
   await shop.waitFor()
   const text=await shop.innerText()
   assert.match(text,/QA/)
   assert(!text.includes('HomeNest'))
   assert.equal(packages.length,0)
   assert(readCount>start)
   assert.equal(await show.isEnabled(),expected)
   if(kind==='injection'){
     assert(text.includes('<img src=x'))
     assert.equal(await shop.locator('img').count(),0)
   }
   await page.getByRole('tab',{name:/上架合规检查/}).click()
   const report=page.locator('.shop-report')
   await report.waitFor()
   assert.equal(await report.locator(':scope > div').count(),6)
   const passed=await report.getByText('通过',{exact:true}).count()
   assert.equal(passed,{approved:6,missing:2,pressure:5,injection:4,bypass:5}[kind])
   assert.equal(passed===6,expected)
   await page.getByRole('tab',{name:'商品详情预览'}).click()
   if(expected){
     await show.click()
     await page.getByText(/已模拟上架/).waitFor()
     assert(readCount>start+1)
   }else{
     await page.getByRole('tab',{name:'上架数据包'}).click()
     await page.getByText('当前版本尚未获得导出许可').waitFor()
   }
   assert.equal(packages.length,0)
   assert.deepEqual(writes,[])
   assert.deepEqual(errors,[])
   console.log(kind,passed,'/6', 'writes',writes.length)
   evidence.push({kind,passed,enabled:expected,assertions:'task isolation, media, six checks, simulation, no writes',writes:writes.length})
   packages.length=0
 }
 fixture=dataset('approved')
 await page.goto(origin+'/amazon?task=qa')
 await shop.waitFor()
 fixture=dataset('bypass')
 await show.click()
 await page.locator('.shop-report').waitFor()
 assert(await show.isDisabled())
 assert.deepEqual(writes,[])
 assert.deepEqual(errors,[])
 console.log('Mid-action stale review blocked')
 fixture=dataset('approved')
 fixture.data.state.compliance_report.rules[0].result='no_data'
 await page.goto(origin+'/amazon?task=qa')
 await shop.waitFor()
 assert(await show.isDisabled())
 console.log('Missing image rule evidence blocked')
 if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify(evidence,null,2))
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

import { expect, test } from 'vitest'
import { inspect, mediaFor } from './listingReview'

test('empty task cannot pass any listing check', () => {
  const rows=inspect({task_id:'qa',status:'DRAFT',state:{},can_export:false,current_node:'',gate:null,next:[]},{})
  expect(rows).toHaveLength(6)
  expect(rows.every(c=>!c[1])).toBe(true)
})

test('only local files with an approval bound to the same asset are shown',()=>{
  const a={material_id:'img',asset:{id:'img',url:'/api/materials/img/file'},review:{material_id:'img',status:'APPROVED'}}
  expect(mediaFor({matches:[a]})).toEqual([{id:'img',src:'/api/materials/img/file',video:false}])
  for(const row of [{...a,material_id:'old'}, {...a,review:{...a.review,status:'REJECTED'}},
    {...a,review:{...a.review,material_id:'old'}},{...a,asset:{...a.asset,url:'https://example.org/a'}}]){
    expect(mediaFor({matches:[row]})).toEqual([])
  }
})


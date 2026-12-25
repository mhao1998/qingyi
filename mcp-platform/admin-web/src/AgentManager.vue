<script setup>
import {ref,computed,onMounted} from 'vue'
import {api} from './api'
import {message} from 'ant-design-vue'
const props=defineProps({rows:Array})
const emit=defineEmits(['configure'])
const data=ref(), creator=ref(), selected=ref('listing'), draft=ref({}), error=ref(''), busy=ref(false)
const item=computed(()=>data.value?.items.find(x=>x.profile===selected.value))
function pick(a){selected.value=a.profile;draft.value={profile:a.profile,revision:a.revision,instruction:a.instruction,provider:a.provider,enabled:a.enabled}}
async function load(){
 try{error.value='';[data.value,creator.value]=await Promise.all([api('/creator-agents/profiles'),api('/creator-agents')]);pick(item.value)}
 catch(e){error.value=e.message}
}
async function save(){
 busy.value=true
 try{await api('/creator-agents/profiles',{method:'PUT',body:draft.value});message.success('执行设置已更新');await load()}
 catch(e){message.error('保存失败，请刷新核对版本和输入')}
 finally{busy.value=false}
}
function row(key){return props.rows.find(r=>r.providerKey===key && r.projectKey===data.value.project)}
function configure(key,name){emit('configure',{row:row(key),key,name,project:data.value.project})}
function model(a){
 if(a.provider==='zhongkey')return '中科云 · deepseek-v4.1-flash-1214'
 const r=row('model_'+a.profile)
 if(r?.baseUrl && r.isEnabled) return r.modelName
 return '跟随默认 · '+(row('model')?.modelName||'待配置')
}
onMounted(load)
</script>
<template>
<section class="agentdesk">
<header><h2>项目 Agent 管理</h2><a-tag v-if="data" :color="data.mode==='live'?'green':'blue'">{{data.project}} · {{data.mode==='live'?'Live':'Mock · 不调用模型'}}</a-tag><a-button @click="load">刷新</a-button></header>
<a-alert v-if="error" type="error" :message="error"/>
<div v-if="item" class="desk">
<nav><template v-for="(a,i) in data.items" :key="a.profile">
<strong v-if="[0,5,6].includes(i)">{{i===0?'业务流程':i===5?'公共能力':'达人营销'}}</strong>
<button :aria-pressed="a.profile===selected" @click="pick(a)">{{a.name}}<small>{{a.enabled?'模型已允许':'规则模式'}}</small></button>
</template></nav>
<article :key="selected">
<h2>{{item.name}} <a-tag>配置 v{{item.revision}}</a-tag></h2>
<p>{{item.purpose}}</p>
<section class="agent-rules"><h3>当前执行规则</h3><ol><li v-for="rule in item.rules" :key="rule">{{rule}}</li></ol></section>
<div class="binding"><div><small>模型配置 · model_{{selected}}</small><b>{{model(item)}}</b></div>
<a-button @click="configure('model','项目默认模型')">默认模型</a-button><a-button type="primary" @click="configure('model_'+selected,item.name+' 模型')">编辑原上游</a-button></div>
<p>独立地址留空时跟随默认模型。支持 DeepSeek 等 OpenAI 兼容服务。正式调用需后端开启 Live 模式，模型配置约 30 秒同步。</p>
<h3>执行设置</h3>
<p>模型来源</p>
<a-radio-group v-model:value="draft.provider" button-style="solid">
<a-radio-button value="upstream">原上游配置</a-radio-button>
<a-radio-button value="zhongkey" :disabled="!data.zhongkey">中科云 · deepseek-v4.1-flash-1214</a-radio-button>
</a-radio-group>
<p v-if="!data.zhongkey">中科云密钥未挂载</p>
<p v-else-if="draft.provider==='zhongkey'">保存并启用后，此节点会将模型输入发送至 www.zhongkey.com，按服务商规则计费。</p>
<p v-else>选择来源并保存，仅对当前节点生效。</p>
<a-switch v-model:checked="draft.enabled" aria-label="允许模型辅助"/> 允许模型辅助 · 关闭后使用原有规则或跳过建议
<p>业务指令仅作用于模型请求。人工审核、工具权限和发布条件仍由服务端控制。</p>
<a-textarea v-model:value="draft.instruction" :maxlength="1200" show-count :rows="3" placeholder="例如优先解释目标市场差异，列出需要人工确认的事实" />
<a-button style="margin:18px 0" :loading="busy" @click="save">保存执行设置</a-button>
<h3>功能与依赖</h3>
<template v-if="selected.startsWith('creator_') && creator">
 <a-divider>达人运行内容</a-divider>
 <template v-if="selected==='creator_understand'"><p>商品特征关键词规则</p><a-tag v-for="f in creator.config.features" :key="f[0]">{{f[0]}} → {{f[1]}} · {{['场景实测','开箱测评','好物清单'][f[3]]}}</a-tag><p>还使用 6 类商品受众与拍摄场景定义。</p></template>
 <template v-else-if="selected==='creator_match'"><p>匹配评分权重</p><a-tag v-for="(v,k) in creator.config.weights" :key="k">{{k}} × {{v}}</a-tag><p>达人目录 {{creator.resources.find(x=>x.name==='creator_catalog.json')?.description}}。合作反馈由演示操作记录。</p></template>
 <template v-else-if="selected==='creator_analyze'"><p>使用达人目录、内容形式、品类知识和目标市场，生成表现估算、拍摄角度和市场提示。</p><p>当前受众与内容数据为演示目录数据。</p></template>
 <template v-else-if="selected==='creator_outreach'"><p>邀约模板</p><pre>{{creator.config.invite_template}}</pre><p>生成待审核草稿。人工批准后记录为模拟发送。</p></template>
 <h4>关联 API</h4><a-tag v-for="x in creator.apis.filter(x=>selected==='creator_understand'?x.path.includes('catalog'):selected==='creator_outreach'?x.path.includes('review')||x.path.endsWith('/run'):x.path.endsWith('/run'))" :key="x.path">{{x.method}} {{x.path}} · {{x.purpose}}</a-tag>
</template>
<template v-if="item.dependencies.api"><p>{{item.dependencies.api}} · {{item.dependencies.stage}}</p>
<p>输入　{{item.dependencies.inputs.join('、')}}</p><p>输出　{{item.dependencies.outputs.join('、')}}</p>
<a-tag v-for="r in item.dependencies.uses" :key="r">{{r}}</a-tag></template>
<div v-for="s in item.skills" :key="s.name" class="skill"><b>{{s.name}}</b><span>{{s.input}} → {{s.output}}</span><small>{{s.status}}</small></div>
<p v-if="selected==='advice'">商品方案、素材建议和人工关卡共用此模型。输出仅供审核参考。</p>
</article></div>
<h3>上游连接与版本记录</h3>
</section>
</template>
<style scoped>
.agentdesk{color:#202739;margin-bottom:16px}.agent-rules{background:#fbfcfe;border:1px solid #dfe5ee;border-radius:10px;padding:16px 20px;margin:20px 0}.agent-rules h3{margin:0 0 10px}.agent-rules ol{margin:0;padding-left:22px}.agent-rules li{padding:4px 0;line-height:1.55}.agentdesk header,.binding,.skill{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.agentdesk header{margin:16px 0}.agentdesk h2{margin:0 auto 0 0;font-size:21px}.desk{background:white;border:1px solid #dde3ee;border-radius:14px;display:grid;grid-template-columns:240px minmax(0,1fr);overflow:hidden;margin-bottom:24px}.desk nav{background:#f7f9fc;padding:14px}.desk nav strong{display:block;margin:10px;color:#626e85}.desk nav button{display:flex;justify-content:space-between;align-items:center;width:100%;padding:12px 9px;border:0;background:transparent;color:inherit;cursor:pointer;border-radius:7px}.desk nav button[aria-pressed=true]{background:#e1eaff;color:#214cb8;font-weight:600}.desk article{padding:24px;overflow-wrap:anywhere}.desk p{color:#59667e;margin:12px 0;line-height:1.65}.binding{background:#f2f6fc;padding:16px;border-radius:10px}.binding div,.skill span{flex:1}.binding b{display:block}.skill{border-top:1px solid #e8ebf0;padding:10px 0}.skill b{min-width:150px}.desk small{color:#657089}@media(max-width:860px){.desk{grid-template-columns:1fr}.desk nav{max-height:220px;overflow:auto}.desk article{padding:14px}}
</style>

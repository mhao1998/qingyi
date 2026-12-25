"""Versioned creator runtime configuration shared by both replicas."""
import json
import secrets
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from ..db import get_conn
from ..config import settings

router = APIRouter(prefix="/api/mcp/creator-config")
DEFAULT = {
 "version":"creator-rules-v1",
 "weights":{"base":25,"category":32,"market":15,"format":3,"engagement":1.5,"conversion":3},
 "features":[["foldable|折叠|พับ","折叠设计","foldable design",0],["oxford|牛津布","牛津布面料","Oxford fabric",1],["portable|便携","便携设计","portable design",2],["wireless|无线","无线连接","wireless connectivity",0],["waterproof|防水","防水设计","water resistance",0],["保湿|moistur","保湿定位","moisturizing focus",0],["轻量|lightweight","轻量设计","lightweight design",2],["无糖|sugar-free|sugar free|sugarfree","无糖配方","sugar-free formula",1],["透气|breathable","透气面料","breathable fabric",0]],
 "invite_template":"Hi {name},\n\nYour {style} on {topic} stood out to us. We’re introducing {product} in {market} and would love to collaborate.\n\nWould you be open to filming {scene}, {angle}? We can send a sample for your honest review. Could you share your rates and availability?\n\nBest,\nCreatorFlow Team"
}
AGENTS=[
 {"id":"understand","name":"商品理解 Agent","api":"POST /api/creator-agents/run","stage":"match","inputs":["product","category","market"],"outputs":["profile.points","profile.audience","profile.focus"],"uses":["features","品类受众知识 PROFILES"],"mode":"特征规则提取"},
 {"id":"match","name":"达人匹配 Agent","api":"POST /api/creator-agents/run","stage":"match","inputs":["profile","creator_catalog","feedback"],"outputs":["ranking.score","ranking.reason"],"uses":["weights","creator_catalog.json","合作反馈"],"mode":"确定性加权评分"},
 {"id":"analyze","name":"达人分析 Agent","api":"POST /api/creator-agents/run","stage":"analysis","inputs":["creator","market"],"outputs":["analysis.clips","analysis.angle","analysis.warning"],"uses":["creator_catalog.json","内容形式规则","品类知识 PROFILES"],"mode":"模拟受众与内容分析"},
 {"id":"outreach","name":"智能建联 Agent","api":"POST /api/creator-agents/run","stage":"invite","inputs":["product","profile","analysis","creator"],"outputs":["draft","run_id","version"],"uses":["invite_template","creator_reviews","人工审批"],"mode":"模板生成，人工批准后仅模拟发送"}
]
def table(c):
 c.execute("CREATE TABLE IF NOT EXISTS creator_config_versions (version TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
def current():
 with get_conn() as c:
  table(c)
  row=c.execute("SELECT payload FROM creator_config_versions ORDER BY rowid DESC LIMIT 1").fetchone()
 return json.loads(row[0]) if row else json.loads(json.dumps(DEFAULT))

class Weights(BaseModel):
 model_config=ConfigDict(extra="forbid",strict=True)
 base:float=Field(ge=0,le=100)
 category:float=Field(ge=0,le=100)
 market:float=Field(ge=0,le=100)
 format:float=Field(ge=0,le=100)
 engagement:float=Field(ge=0,le=10)
 conversion:float=Field(ge=0,le=10)
class Save(BaseModel):
 model_config=ConfigDict(extra="forbid")
 expected_version:str
 weights:Weights
 features:list[list]=Field(min_length=1,max_length=30)
 invite_template:str=Field(min_length=10,max_length=4000)

def authorize(request):
 value=request.headers.get("X-Internal-Token","")
 if not value or not secrets.compare_digest(value,settings.mcp_admin_internal_token):
  raise HTTPException(403,"无权读取或修改配置")

@router.get("")
def get_config(request:Request):
 authorize(request)
 return {"config":current(),"agents":AGENTS,"apis":[{"method":"GET","path":"/api/creator-agents/catalog","purpose":"读取模拟达人目录"},{"method":"POST","path":"/api/creator-agents/run","purpose":"运行匹配、分析或邀约链路"},{"method":"GET","path":"/api/creator-agents/pending","purpose":"读取当前用户待审核草稿"},{"method":"POST","path":"/api/creator-agents/{run_id}/review","purpose":"按草稿版本审批，仅模拟发送"}],"resources":[{"name":"creator_catalog.json","description":"32 位模拟达人，运行时读取，当前只读"},{"name":"PROFILES","description":"6 类商品受众和拍摄场景知识，当前随代码版本维护"},{"name":"creator_reviews","description":"按用户隔离的草稿和人工审批记录"}],"constraints":["API 地址由代码注册，不能通过配置替换为任意外部地址","配置修改后生成新版本，旧草稿审批将被拒绝","不调用外部模型或真实消息发送工具"]}
@router.put("")
def save_config(body:Save,request:Request):
 authorize(request)
 import string
 allowed={"name","style","topic","product","market","scene","angle"}
 try:
  for _,field,spec,conv in string.Formatter().parse(body.invite_template):
   if field is not None and (field not in allowed or spec or conv):
    raise ValueError("模板仅支持列出的简单变量")
  for row in body.features:
   if len(row)!=4 or any(not isinstance(x,str) or not x.strip() or len(x)>100 for x in row[:3]) or type(row[3]) is not int or row[3] not in (0,1,2):
    raise ValueError("特征需为 [关键词,中文卖点,英文卖点,形式编号0至2]")
   # Literal keywords separated by | keep configuration deterministic and bounded.
   if any(ch in row[0] for ch in "()[]{}*+?\\^$"):
    raise ValueError("关键词仅支持普通文字及 | 分隔")
 except ValueError as e:raise HTTPException(422,str(e))
 payload=body.model_dump(exclude={"expected_version"})
 payload["version"]="creator-"+uuid4().hex[:12]
 with get_conn() as c:
  table(c)
  c.execute("BEGIN IMMEDIATE")
  old=c.execute("SELECT version FROM creator_config_versions ORDER BY rowid DESC LIMIT 1").fetchone()
  if (old[0] if old else DEFAULT["version"])!=body.expected_version:
   raise HTTPException(409,"配置版本已更新，请重新加载后编辑")
  c.execute("INSERT INTO creator_config_versions(version,payload) VALUES(?,?)",(payload["version"],json.dumps(payload,ensure_ascii=False)))
 return {"config":payload}

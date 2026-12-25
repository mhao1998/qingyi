"""TikTok demo: deterministic LangGraph agents, no external model or messaging tool."""
import json
import re
from pathlib import Path
from typing import Literal, TypedDict
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from ..auth import service as auth
from ..db import get_conn
from .creator_config import current

router = APIRouter(prefix="/api/creator-agents")
VERSION = "creator-rules-v1"
PEOPLE = json.loads(Path(__file__).with_name("creator_catalog.json").read_text("utf-8"))
MARKETS = ["美国", "英国", "加拿大", "新加坡", "马来西亚", "泰国", "印尼", "越南", "菲律宾"]
EN = ["the US", "the UK", "Canada", "Singapore", "Malaysia", "Thailand", "Indonesia", "Vietnam", "the Philippines"]
FORMATS = ["场景实测", "开箱测评", "好物清单"]
STYLES = ["real-life demo", "unboxing", "favorites roundup"]
# Category knowledge is deliberately separate from facts extracted from the title.
PROFILES = [
    ("收纳", "小户型住户与家庭整理爱好者", "home organization", "a before-and-after closet makeover"),
    ("美妆", "关注日常护肤与妆容的消费者", "beauty routines", "a morning routine"),
    ("户外", "周末出行与健身人群", "active living", "a weekend packing routine"),
    ("数码", "重视便携性与效率的数码用户", "tech reviews", "a desk setup walkthrough"),
    ("食品", "关注风味和便捷饮食的消费者", "food discoveries", "a taste test"),
    ("穿搭", "寻找日常穿搭灵感的消费者", "everyday style", "a styling challenge"),
]
FEATURES = [
    ("foldable|折叠|พับ", "折叠设计", "foldable design", 0),
    ("oxford|牛津布", "牛津布面料", "Oxford fabric", 1),
    ("portable|便携", "便携设计", "portable design", 2),
    ("wireless|无线", "无线连接", "wireless connectivity", 0),
    ("waterproof|防水", "防水设计", "water resistance", 0),
    ("保湿|moistur", "保湿定位", "moisturizing focus", 0),
    ("轻量|lightweight", "轻量设计", "lightweight design", 2),
    ("无糖|sugar.free", "无糖配方", "sugar-free formula", 1),
    ("透气|breathable", "透气面料", "breathable fabric", 0),
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    product: str = Field(min_length=1, max_length=500)
    category: int = Field(ge=0, le=5)
    market: int = Field(ge=0, le=8)
    stage: Literal["match", "analysis", "invite"]
    creator: int | None = Field(default=None, ge=0, le=31)
    feedback: list[int] = Field(min_length=32, max_length=32)

    @model_validator(mode="after")
    def valid(self):
        if self.stage != "match" and self.creator is None:
            raise ValueError("请先选择达人")
        if not set(self.feedback) <= {-5, 0, 5}:
            raise ValueError("反馈只能是 -5、0、5")
        return self


class State(TypedDict, total=False):
    query: Input
    profile: dict
    ranking: list
    analysis: dict
    draft: str
    trace: list
    config: dict


def understand(s: State):
    q = s["query"]
    hits = [(cn, en, fmt) for pattern, cn, en, fmt in s["config"]["features"] if any(word.lower() in q.product.lower() for word in pattern.split("|"))]
    size = re.search(r"\d+(?:\.\d+)?\s*(?:ml|kg|l|g|升|毫升)(?![a-z])", q.product, re.I)
    points = [h[0] for h in hits]
    if size:
        points.append(size[0])
    return {"profile": {"points": points, "audience": MARKETS[q.market] + " · " + PROFILES[q.category][1],
                        "focus": hits[0][1] if hits else "", "format": hits[0][2] if hits else None},
            "trace": ["商品理解"]}


def match(s: State):
    q = s["query"]
    ranking = []
    w = s["config"]["weights"]
    for p in PEOPLE:
        category, market = p["c"] == q.category, p["m"] == q.market
        fit = p["t"] == s["profile"]["format"]
        feedback = q.feedback[p["i"]]
        score = w["base"] + w["category"] * category + w["market"] * market + w["format"] * fit + p["e"] * w["engagement"] + p["v"] * w["conversion"] + feedback
        reasons = ["品类一致" if category else "跨品类候选",
                   "市场一致" if market else "主市场不同",
                   f'{FORMATS[p["t"]]} · 转化 {p["v"]}%']
        if fit:
            reasons.append(s["profile"]["points"][0] + f'适合该形式 +{w["format"]}')
        if feedback:
            reasons.append(f"合作反馈 {feedback:+d} 分")
        ranking.append({"id": p["i"], "score": min(100, int(score + .5)), "reason": " · ".join(reasons)})
    ranking.sort(key=lambda r: -r["score"])
    return {"ranking": ranking, "trace": s["trace"] + ["达人匹配"]}


def analyze(s: State):
    q = s["query"]
    p = PEOPLE[q.creator]
    topic = PROFILES[p["c"]][0]
    clips = []
    for i, hook in enumerate(["日常挑战与使用前后对比", "拆箱、细节特写与上手体验", "同类产品横向对比"]):
        views = round(p["f"] * (.82 if i == p["t"] else .32 + .08 * i), 1)
        clips.append({"title": topic + " · " + hook, "views": views, "format": i})
    best = max(clips, key=lambda c: c["views"])
    angle = ["展示真实使用前后的变化", "拍摄开箱过程和材质细节", "放进同类好物清单做对比"][best["format"]]
    return {"analysis": {"clips": clips, "best": best["format"], "angle": angle,
                         "country": MARKETS[p["m"]], "share": 65 + p["i"] % 20,
                         "age": "18–24" if p["i"] % 2 else "25–34", "female": 44 + p["i"] % 30,
                         "warning": "受众主市场不同，合作前请核对目标地区覆盖。" if p["m"] != q.market else "受众主市场与目标地区一致。"},
            "trace": s["trace"] + ["达人分析"]}


def outreach(s: State):
    q = s["query"]
    p, analysis = PEOPLE[q.creator], s["analysis"]
    name = re.sub(r"[^a-zA-Z0-9 .&'()/+-]", " ", q.product).strip()
    if not re.search("[a-zA-Z]{3}", name):
        name = "our new product for " + PROFILES[q.category][2]
    focus = s["profile"]["focus"]
    angle = "highlighting the " + focus if focus else "showing how it fits into everyday life"
    draft = s["config"]["invite_template"].format(name=p["n"].split()[0],style=STYLES[analysis["best"]],topic=PROFILES[p["c"]][2],product=name,market=EN[q.market],scene=PROFILES[q.category][3],angle=angle)
    return {"draft": draft, "trace": s["trace"] + ["智能建联"]}


def build():
    graph = StateGraph(State)
    for node in (understand, match, analyze, outreach):
        graph.add_node(node)
    graph.add_edge(START, "understand")
    graph.add_edge("understand", "match")
    graph.add_conditional_edges("match", lambda s: END if s["query"].stage == "match" else "analyze")
    graph.add_conditional_edges("analyze", lambda s: "outreach" if s["query"].stage == "invite" else END)
    graph.add_edge("outreach", END)
    return graph.compile()


workflow = build()


def owner(request):
    try:
        return auth.require_role(request, "ADMIN", "OPERATOR")["id"]
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/catalog")
def catalog():
    return PEOPLE


def ensure_table(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS creator_reviews (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, version TEXT NOT NULL,
        product TEXT, category INTEGER, market INTEGER, creator INTEGER, draft TEXT,
        status TEXT DEFAULT 'pending', final_text TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        decided_at TEXT)""")


@router.post("/run")
def run(q: Input, request: Request):
    user = owner(request)
    config = current()
    result = workflow.invoke({"query": q, "config":config})
    from .agent_profiles import suggest
    notes = {}
    for key,field in zip(("understand","match","analyze","outreach"),("profile","ranking","analysis","draft")):
        if field not in result: continue
        facts = result[field]
        note = suggest("creator_"+key,{"product":q.product,"market":MARKETS[q.market],"result":facts[:3] if field=="ranking" else facts})
        if note:
            if field=="draft": result[field]=note
            else: notes[key]=note
    result["model_notes"]=notes
    result.pop("query")
    result.pop("config",None)
    result.update(version=config["version"], run_id=uuid4().hex, dependencies={"agents":result["trace"],"rules_version":config["version"],"catalog":"creator_catalog.json","template":"invite_template" if q.stage=="invite" else None})
    if "draft" in result:
        with get_conn() as conn:
            ensure_table(conn)
            conn.execute("""INSERT INTO creator_reviews(id,owner,version,product,category,market,creator,draft)
                            VALUES(?,?,?,?,?,?,?,?)""",
                         (result["run_id"], user, config["version"], q.product, q.category, q.market, q.creator, result["draft"]))
        result["status"] = "pending"
    return result


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    version: str
    approve: StrictBool
    text: str = Field(min_length=1, max_length=4000)


@router.post("/{run_id}/review")
def review(run_id: str, decision: Decision, request: Request):
    user = owner(request)
    version = current()["version"]
    status = "simulated" if decision.approve else "rejected"
    with get_conn() as conn:
        ensure_table(conn)
        updated = conn.execute("""UPDATE creator_reviews SET status=?, final_text=?, decided_at=CURRENT_TIMESTAMP
            WHERE id=? AND owner=? AND version=? AND status='pending'""",
            (status, decision.text, run_id, user, version))
        if decision.version != version or updated.rowcount != 1:
            raise HTTPException(409, "草稿版本失效、已审或无权审核，请重新生成")
    return {"status": status}


@router.get("/pending")
def pending(request: Request):
    user = owner(request)
    with get_conn() as conn:
        ensure_table(conn)
        rows = conn.execute("""SELECT id AS run_id, product, category, market, creator, draft, version
            FROM creator_reviews WHERE owner=? AND status='pending' AND version=?
            ORDER BY rowid DESC LIMIT 20""", (user, current()["version"]))
        return [dict(row) for row in rows]


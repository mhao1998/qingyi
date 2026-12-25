"""qingyi FastAPI 入口。

Phase 1 只做运行底座：健康检查、任务创建/查询、元信息。
LangGraph 父图与 4 个 Gate 在 Phase 3 接入。
"""

from __future__ import annotations

import json
import ipaddress
import socket
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlparse

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from .services.creator_agents import router as creator_router
from .auth import service as auth_service
from .auth import store as auth_store
from .auth.security import hash_password
from .config import settings
from .db import get_conn, init_db, table_count
from .domain.schemas import GateResumePayload, ListingDraft, ProductBrief
from .eval.summary import build_summary
from .eval.online import bad_cases, bad_cases_csv, build_online_summary
from .eval.store import list_runs
from .graph import repository as graph_repo
from .graph.repository import list_events
from .graph.service import get_service
from .amazon.pipeline import AmazonInput, build_ab_package, build_package as build_amazon_package
from .amazon.llm import LLMError
from .amazon import llm as llm_module
from .amazon.image_check import check_image
from .amazon.image_store import (
    get_image,
    image_assets,
    list_images,
    object_path,
    save_image,
    update_license,
)
from .amazon.sample import SAMPLE as AMAZON_SAMPLE
from .amazon.exporter import build_package_zip, write_package_zip
from .amazon.platform_export import build_amazon_flat_file, build_shopee_workbook
from .amazon.csv_import import parse_ads_csv, parse_reviews_csv
from .amazon.inventory import parse_inventory_csv
from .amazon.store import (
    get_run as get_amazon_run,
    list_runs as list_amazon_runs,
    review_run as review_amazon_run,
    save_run as save_amazon_run,
)
from .market.candidates import (
    get_candidate as get_market_candidate,
    list_candidates as list_market_candidates,
    load_candidates as load_market_candidates,
    merge_candidates as merge_market_candidates,
    meta as market_meta,
)
from .locks import task_lock
from .observability import logger, metrics, new_request_id, setup_logging
from .market.shopee_candidates import map_shopee_items
from .market.cn_candidates import cn_candidate_meta, list_cn_candidates
from .market.candidate_bridge import get_candidate_snapshot
from .market.qualification import (
    attach_links,
    build_qualification,
    build_scorecard,
    dequeue,
    delete_decision,
    enqueue,
    get_decision,
    list_queue,
    save_decision,
    task_for_candidate,
)
from .pricing.landed_cost import estimate
from .pricing.profile import load_profile
from .pricing.report import build_report
from .seed import seed
from .services.media_pipeline.runner import (
    create_task as create_media_pipeline,
    get_task as get_media_pipeline,
    run_task as run_media_pipeline,
)
from .services.mcp_client import BUSINESS_TOOLS
from .services.mcp_client import McpClientError
from .services.mcp_client import get_tool_provider
from .services.package_service import build_package
from .services import shopee_market
from .services import brief_advice
from .services import material_advice
from .services import gate_advice
from .skills.material.tools import TOOL_SCHEMAS
from .skills.compliance.tools import TOOL_SCHEMAS as COMPLIANCE_TOOL_SCHEMAS
from .skills.listing.tools import TOOL_SCHEMAS as LISTING_TOOL_SCHEMAS
from .services.zhixia import ZhixiaError
from .skills.listing import image_lint, listing_lint, spec_consistency
from .skills.listing import keyword_research
from .skills.listing.keyword_research import KeywordPlan
from .skills.material.matching import regenerate_need
from .skills.ops import ad_diagnosis, review_analysis
from .skills.registry import list_skills as list_skill_registry
from .skills.selection import product_strategy
from .services.agent_router import list_intents as list_agent_intents, route as route_agent


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "家居收纳": ["กล่องเก็บของ", "ชั้นวางของ", "กล่องเก็บของใต้เตียง"],
    "家居家具": ["โต๊ะพับ"],
}

_candidate_collect_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging("DEBUG" if settings.app_env == "local" else "INFO")
    init_db()
    # 首次启动自动导入 fixtures，保证一条命令即可演示；seed 本身是幂等的。
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM product").fetchone()
    if int(row["c"]) == 0:
        seed()
    created_admin = auth_service.ensure_default_admin()
    if created_admin:
        logger.warning(
            "默认管理员已创建，请尽快修改口令",
            extra={"event": "bootstrap_admin", "user": created_admin["username"]},
        )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="跨境商品开发与 Listing 运营多 Agent 平台",
    lifespan=lifespan,
)

app.include_router(creator_router)
from .services.creator_config import router as creator_config_router
from .services import agent_profiles
app.include_router(creator_config_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 免登录路径：健康检查、登录本身、接口文档、MCP 服务间调用、报告静态产物。
PUBLIC_PATHS = {
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/api/auth/login",
}
PUBLIC_PREFIXES = ("/reports/", "/api/mcp/")

# Gate 审批权限：G4 是把关环节，只允许审核与管理员
GATE_ROLES: dict[str, tuple[str, ...]] = {
    "G1": ("ADMIN", "OPERATOR"),
    "G2": ("ADMIN", "OPERATOR"),
    "G3": ("ADMIN", "OPERATOR"),
    "G4": ("ADMIN", "REVIEWER"),
}


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """保护 /api 业务接口：Cookie 或 Bearer 令牌二选一，校验通过再用。"""

    path = request.url.path
    should_guard = (
        settings.auth_enabled
        and path.startswith("/api/")
        and path not in PUBLIC_PATHS
        and not path.startswith(PUBLIC_PREFIXES)
        and request.method != "OPTIONS"
    )
    if not should_guard:
        if settings.auth_enabled and path.startswith("/api/"):
            try:
                request.state.user = auth_service.resolve_user(request)
            except auth_service.AuthError:
                request.state.user = None
        return await call_next(request)

    try:
        request.state.user = auth_service.resolve_user(request)
    except auth_service.AuthError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": str(exc), "code": "UNAUTHORIZED"},
        )
    if request.state.user is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "未登录或登录已过期", "code": "UNAUTHORIZED"},
        )
    return await call_next(request)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    """请求 ID + 结构化访问日志 + 指标采集；包在最外层，401/500 也能被记录。"""

    request_id = new_request_id(request.headers.get("x-request-id"))
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - started) * 1000
        route = request.scope.get("route")
        metrics.observe(request.method, getattr(route, "path", request.url.path), 500, duration_ms)
        logger.exception(
            "request_failed",
            extra={
                "event": "request_failed",
                "method": request.method,
                "path": request.url.path,
                "status": 500,
                "duration_ms": round(duration_ms, 1),
            },
        )
        raise

    duration_ms = (time.perf_counter() - started) * 1000
    route = request.scope.get("route")
    path_template = getattr(route, "path", None) or request.url.path
    metrics.observe(request.method, path_template, response.status_code, duration_ms)
    response.headers["X-Request-ID"] = request_id
    user = getattr(request.state, "user", None)
    logger.info(
        "request",
        extra={
            "event": "request",
            "method": request.method,
            "path": path_template,
            "status": response.status_code,
            "duration_ms": round(duration_ms, 1),
            "user": (user or {}).get("username"),
        },
    )
    return response

# 报告产物（成本瀑布 SVG/PNG、单位经济 Markdown）直接静态暴露，方便浏览器查看
REPORTS_DIR = Path(__file__).resolve().parents[2] / "data" / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/reports", StaticFiles(directory=str(REPORTS_DIR)), name="reports")


class TaskCreate(BaseModel):
    platform: str = Field(default="amazon", examples=["amazon", "tiktok_shop", "shopee"])
    site: str = Field(default="US", examples=["US", "UK", "BR", "VN"])
    locale: str = Field(default="en-US", examples=["en-US", "pt-BR"])
    category: str = Field(default="home", examples=["home", "apparel", "accessories"])
    mode: Literal["NEW_PRODUCT", "LISTING_ONLY"] = "NEW_PRODUCT"
    data_source: Literal["FIXTURE", "MANUAL"] = "MANUAL"
    product_name: str | None = None
    competitor_asins: list[str] = Field(default_factory=list)
    candidate_id: str | None = None
    material_asset_id: str | None = None


class MediaTaskCreate(BaseModel):
    asset_id: str = Field(min_length=1)
    simulate_fail_step: str | None = None


class McpListingValidate(BaseModel):
    title: str = ""
    bullet_points: list[str] = Field(default_factory=list)
    search_terms: str = ""
    platform: str = "amazon"
    locale: str = "en-US"
    spec_table: dict[str, str] = Field(default_factory=dict)


class McpToolCall(BaseModel):
    arguments: dict = Field(default_factory=dict)


class CandidateCollect(BaseModel):
    site: str = Field(default="TH", examples=["TH"])
    keywords: list[str] = Field(default_factory=list)
    category: str = "自定义采集"
    category_id: int | None = None
    level: int = 1
    limit: int = 10
    mode: Literal["keyword", "category", "shopee_category"] = "keyword"


class TaskOut(BaseModel):
    id: str
    platform: str
    site: str
    locale: str
    category: str
    mode: str
    data_source: str = "MANUAL"
    product_name: str | None
    competitor_asins: list[str]
    candidate_id: str | None = None
    candidate_title: str | None = None
    candidate_source: str | None = None
    status: str
    current_node: str
    content_revision: int
    created_at: str
    updated_at: str


def row_to_task(row) -> TaskOut:
    candidate = json.loads(row["candidate_json"] or "null") if "candidate_json" in row.keys() else None
    return TaskOut(
        id=row["id"],
        platform=row["platform"],
        site=row["site"],
        locale=row["locale"],
        category=row["category"],
        mode=row["mode"],
        data_source=(row["data_source"] if "data_source" in row.keys() else None) or "MANUAL",
        product_name=row["product_name"],
        competitor_asins=json.loads(row["competitor_asins_json"] or "[]"),
        candidate_id=(candidate or {}).get("id"),
        candidate_title=(candidate or {}).get("title"),
        candidate_source=(candidate or {}).get("source"),
        status=row["status"],
        current_node=row["current_node"],
        content_revision=int(row["content_revision"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@app.get("/health")
def health() -> dict:
    snapshot = metrics.snapshot()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "env": settings.app_env,
        "uptime_seconds": snapshot["uptime_seconds"],
        "model_mode": settings.model_mode,
        "retrieval_backend": settings.retrieval_backend,
        "embedding_provider": settings.embedding_provider,
        "rerank_provider": settings.rerank_provider,
        "object_store": settings.object_store,
        "database": str(settings.database_path),
        "tables": table_count(),
        "auth_enabled": settings.auth_enabled,
        "requests_total": snapshot["requests_total"],
        "errors_5xx_total": snapshot["errors_5xx_total"],
    }


@app.get("/metrics")
def prometheus_metrics() -> Response:
    """Prometheus 抓取端点（免登录，便于监控系统直接采集）。"""

    return Response(content=metrics.render_prometheus(), media_type="text/plain; version=0.0.4")


@app.get("/api/system/metrics")
def system_metrics() -> dict:
    """人看的指标快照：总请求量、错误数与各路由 P50/P95。"""

    return metrics.snapshot()



class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    role: Literal["ADMIN", "OPERATOR", "REVIEWER"] = "OPERATOR"
    display_name: str | None = Field(default=None, max_length=64)


@app.post("/api/auth/login")
def auth_login(payload: LoginIn) -> Response:
    """校验口令，签发 JWT 并写入 HttpOnly Cookie（图片、下载也能带上身份）。"""

    try:
        result = auth_service.login(payload.username, payload.password)
    except auth_service.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    response = JSONResponse(
        {
            "user": result["user"],
            "expires_in": result["expires_in"],
            "expires_at": result["expires_at"],
        }
    )
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=result["access_token"],
        max_age=result["expires_in"],
        httponly=True,
        samesite="lax",
        # 只有明确的生产环境才强制 HTTPS Cookie；本地/容器内是 http，否则 Cookie 不会被回传
        secure=settings.app_env in {"prod", "production"},
        path="/",
    )
    return response


@app.post("/api/auth/logout", status_code=204)
def auth_logout() -> Response:
    response = Response(status_code=204)
    response.delete_cookie(settings.auth_cookie_name, path="/")
    return response


@app.get("/api/auth/me")
def auth_me(request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return {"user": user, "auth_enabled": settings.auth_enabled}


@app.get("/api/auth/users")
def auth_list_users(request: Request) -> list[dict]:
    try:
        auth_service.require_role(request, "ADMIN")
    except auth_service.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return auth_store.list_users()


@app.post("/api/auth/users", status_code=201)
def auth_create_user(payload: UserCreate, request: Request) -> dict:
    try:
        auth_service.require_role(request, "ADMIN")
    except auth_service.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    if auth_store.get_by_username(payload.username):
        raise HTTPException(status_code=409, detail="用户名已存在")
    created = auth_store.create_user(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        display_name=payload.display_name,
    )
    return created


@app.get("/api/meta")
def meta() -> dict:
    return {
        "platforms": ["amazon", "tiktok_shop", "shopee", "shopify"],
        "agents": [
            "selection_insight",
            "listing_creation",
            "material_matching",
            "compliance_launch",
        ],
        "gates": [
            {"code": "G1", "name": "选题确认"},
            {"code": "G2", "name": "方案确认"},
            {"code": "G3", "name": "素材任务"},
            {"code": "G4", "name": "内容审核"},
        ],
        "numbers": {
            "recall_top_k": 20,
            "rerank_top_k": 5,
            "rerank_min_score": 0.75,
            "media_steps": 8,
            "max_rewrite_rounds": 3,
        },
    }


@app.get("/api/cost/demo")
def cost_demo(country: str = "TH", platform: str = "tiktok_shop") -> dict:
    """三款候选的单位经济对比（真实费率 + 明确假设）。"""

    return build_report(country=country, platform=platform)


@app.get("/api/cost/estimate")
def cost_estimate(
    product_cost_cny: float,
    weight_g: float,
    volume_cm3: float,
    selling_price_local: float,
    country: str = "TH",
    platform: str = "tiktok_shop",
    duty_rate: float | None = None,
) -> dict:
    """单件商品的到岸成本、毛利和盈亏价；参数改了立刻能重算。"""

    profile = load_profile(country, platform)
    breakdown = estimate(
        profile,
        product_cost_cny=product_cost_cny,
        weight_g=weight_g,
        volume_cm3=volume_cm3,
        selling_price_local=selling_price_local,
        duty_rate=duty_rate,
    )
    return breakdown.as_dict()


class CandidateDecisionPayload(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str = ""
    operator: str = Field(default="operator", min_length=1, max_length=100)


class QualificationQueuePayload(BaseModel):
    candidate_ids: list[str] = Field(default_factory=list, min_length=1)
    source: str = Field(default="选品池", max_length=40)


class AmazonBuildPayload(BaseModel):
    product_name: str
    category: str = "Home & Kitchen"
    brand: str = ""
    target_price: float = Field(gt=0)
    target_user: str = ""
    usage_scenarios: list[str] = Field(default_factory=list)
    selling_points: list[str] = Field(min_length=1)
    specs: dict[str, str] = Field(min_length=1)
    keywords: list[str] = Field(default_factory=list)
    competitor_titles: list[str] = Field(default_factory=list)
    reviews: list[dict] = Field(default_factory=list)
    ads: dict[str, float] = Field(default_factory=dict)
    forbidden_words: list[str] = Field(default_factory=list)
    gtin: str = ""
    manufacturer: str = ""
    country_of_origin: str = ""
    certification: str = ""
    image_ids: list[str] = Field(default_factory=list)


class AgentRoutePayload(BaseModel):
    intent: str
    platform: str = "amazon"
    inputs: list[str] = Field(default_factory=list)


class AmazonImageLicensePayload(BaseModel):
    license_status: Literal["unknown", "authorized", "generated"]


class AmazonImageUrlPayload(BaseModel):
    url: str
    source_site: str = "taobao"
    license_status: Literal["unknown", "authorized", "generated"] = "authorized"


class AmazonReviewPayload(BaseModel):
    decision: Literal["approved", "rejected"]
    operator: str = Field(default="operator", min_length=1, max_length=100)
    note: str = Field(default="", max_length=500)


def _attach_package_export(package: dict, run: dict) -> None:
    """生成上架包 ZIP 落盘，并把下载地址回填到结果里。"""

    download_url = f"/api/amazon/runs/{run['id']}/package.zip"
    try:
        path = write_package_zip(package, run["id"])
    except OSError:
        package["export"] = {"download_url": download_url}
        return
    package["export"] = {
        "zip_name": path.name,
        "zip_path": str(path),
        "download_url": download_url,
    }


@app.post("/api/amazon/build")
def amazon_build(payload: AmazonBuildPayload) -> dict:
    """Amazon 单品上架包：Listing + 合规 + 关键词 + 评论 + 广告 + 评测。"""

    data = AmazonInput(**payload.model_dump(exclude={"image_ids"}))
    package = build_amazon_package(data)
    package["image_assets"] = image_assets(payload.image_ids)
    run = save_amazon_run(data.product_name, package)
    package["run"] = run
    _attach_package_export(package, run)
    return package


@app.post("/api/amazon/build/ab")
def amazon_build_ab(payload: AmazonBuildPayload) -> dict:
    """同一商品生成 A/B 两版 Listing，并分别跑合规、关键词覆盖和 Token 统计。"""

    data = AmazonInput(**payload.model_dump(exclude={"image_ids"}))
    try:
        result = build_ab_package(data)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"llm_failed: {exc}") from exc
    result["a"]["image_assets"] = image_assets(payload.image_ids)
    result["b"]["image_assets"] = image_assets(payload.image_ids)
    result["a"]["run"] = save_amazon_run(data.product_name, result["a"])
    result["b"]["run"] = save_amazon_run(data.product_name, result["b"])
    _attach_package_export(result["a"], result["a"]["run"])
    _attach_package_export(result["b"], result["b"]["run"])
    return result


@app.get("/api/amazon/llm/status")
def amazon_llm_status(profile: str = "default") -> dict:
    """当前模型状态：模型名、地址来源（MCP 管理台 / .env）与可用性。"""

    return llm_module.describe(profile)


@app.post("/api/amazon/image/check")
async def amazon_image_check(request: Request) -> dict:
    """主图合规检查：尺寸/比例/白底/主体占比/格式。body 为图片二进制。"""

    data = await request.body()
    filename = request.headers.get("x-filename", "image")
    try:
        return check_image(data, filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _validate_public_image_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("只支持 http/https 图片地址")
    try:
        address = ipaddress.ip_address(socket.gethostbyname(parsed.hostname))
    except (OSError, ValueError) as exc:
        raise ValueError("域名无法解析") from exc
    if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved:
        raise ValueError("不允许内网地址")


@app.post("/api/amazon/image/import")
async def amazon_image_import(request: Request) -> dict:
    """本地上传图片：记录来源站点、授权状态、哈希和合规结果。"""

    data = await request.body()
    headers = request.headers
    try:
        return save_image(
            data,
            filename=unquote(headers.get("x-filename", "image")),
            source_url=headers.get("x-source-url", ""),
            source_site=headers.get("x-source-site", "upload"),
            license_status=headers.get("x-license-status", "authorized"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/amazon/image/import-url")
def amazon_image_import_url(payload: AmazonImageUrlPayload) -> dict:
    """从图片 URL 导入（淘宝/抖音/1688 等），下载后记录来源与授权。"""

    try:
        _validate_public_image_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        response = httpx.get(payload.url, follow_redirects=True, timeout=20)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"图片下载失败：{type(exc).__name__}") from exc
    data = response.content
    if not data:
        raise HTTPException(status_code=400, detail="图片内容为空")
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片超过 8MB")
    filename = Path(urlparse(payload.url).path).name or "remote-image"
    try:
        return save_image(
            data,
            filename=filename,
            source_url=payload.url,
            source_site=payload.source_site,
            license_status=payload.license_status,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/amazon/images")
def amazon_images(limit: int = 20) -> list[dict]:
    return list_images(limit)


@app.get("/api/amazon/images/{image_id}/file")
def amazon_image_file(image_id: str) -> FileResponse:
    image = get_image(image_id)
    if image is None:
        raise HTTPException(status_code=404, detail="image_not_found")
    path = object_path(image)
    if not path.exists():
        raise HTTPException(status_code=404, detail="image_file_not_found")
    return FileResponse(path)


@app.post("/api/amazon/images/{image_id}/license")
def amazon_image_license(image_id: str, payload: AmazonImageLicensePayload) -> dict:
    try:
        image = update_license(image_id, payload.license_status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if image is None:
        raise HTTPException(status_code=404, detail="image_not_found")
    return image


@app.get("/api/amazon/sample")
def amazon_sample() -> dict:
    """演示输入，前端可一键载入后修改。"""

    return {
        "product_name": AMAZON_SAMPLE.product_name,
        "category": AMAZON_SAMPLE.category,
        "brand": AMAZON_SAMPLE.brand,
        "target_price": AMAZON_SAMPLE.target_price,
        "target_user": AMAZON_SAMPLE.target_user,
        "usage_scenarios": AMAZON_SAMPLE.usage_scenarios,
        "selling_points": AMAZON_SAMPLE.selling_points,
        "specs": AMAZON_SAMPLE.specs,
        "keywords": AMAZON_SAMPLE.keywords,
        "competitor_titles": AMAZON_SAMPLE.competitor_titles,
        "reviews": AMAZON_SAMPLE.reviews,
        "ads": AMAZON_SAMPLE.ads,
        "forbidden_words": AMAZON_SAMPLE.forbidden_words,
    }


@app.post("/api/amazon/import/reviews")
async def amazon_import_reviews(request: Request) -> dict:
    """导入评论 CSV（rating/title/body，支持中英文表头）。"""

    text = (await request.body()).decode("utf-8-sig", errors="replace")
    try:
        return parse_reviews_csv(text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/amazon/import/ads")
async def amazon_import_ads(request: Request) -> dict:
    """导入广告 CSV（impressions/clicks/orders/spend/sales，多行自动汇总）。"""

    text = (await request.body()).decode("utf-8-sig", errors="replace")
    try:
        return parse_ads_csv(text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/amazon/import/inventory")
async def amazon_import_inventory(request: Request) -> dict:
    """导入库存 CSV，返回覆盖天数/补货点/建议补货量/断货日期。"""

    text = (await request.body()).decode("utf-8-sig", errors="replace")
    try:
        return parse_inventory_csv(text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/amazon/runs")
def amazon_runs(limit: int = 20) -> list[dict]:
    return list_amazon_runs(limit)


@app.get("/api/amazon/runs/{run_id}")
def amazon_run_detail(run_id: str) -> dict:
    run = get_amazon_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="amazon_run_not_found")
    return run


@app.get("/api/amazon/runs/{run_id}/package.zip")
def amazon_run_package_zip(run_id: str) -> Response:
    """下载上架包 ZIP：Listing、合规、关键词、评论、广告、评测与图片素材。"""

    record = get_amazon_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="amazon_run_not_found")
    package = record["package"]
    package["run"] = record["run"]
    content = build_package_zip(package)
    filename = f"amazon_package_{run_id}.zip"
    return Response(
        content=content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/amazon/runs/{run_id}/flat-file")
def amazon_run_flat_file(run_id: str, format: Literal["csv", "txt"] = "txt") -> Response:
    """下载 Amazon 平铺模板，csv / txt 两种格式。"""

    record = get_amazon_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="amazon_run_not_found")
    package = record["package"]
    package["run"] = record["run"]
    flat = build_amazon_flat_file(package)
    if format == "csv":
        return Response(
            content=flat["csv"],
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="amazon_flat_file_{run_id}.csv"'},
        )
    return Response(
        content=flat["txt"],
        media_type="text/tab-separated-values; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="amazon_flat_file_{run_id}.txt"'},
    )


@app.get("/api/amazon/runs/{run_id}/shopee-template.xlsx")
def amazon_run_shopee_template(run_id: str) -> Response:
    """下载 Shopee 批量上传模板（泰/英双语列头）。"""

    record = get_amazon_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="amazon_run_not_found")
    package = record["package"]
    package["run"] = record["run"]
    return Response(
        content=build_shopee_workbook(package),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="shopee_mass_upload_{run_id}.xlsx"'},
    )


@app.post("/api/amazon/runs/{run_id}/review")
def amazon_run_review(run_id: str, payload: AmazonReviewPayload, request: Request) -> dict:
    operator = payload.operator
    if settings.auth_enabled:
        operator = auth_service.require_user(request)["username"]
    try:
        run = review_amazon_run(run_id, payload.decision, operator, payload.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if run is None:
        raise HTTPException(status_code=404, detail="amazon_run_not_found")
    return run


@app.get("/api/cn-candidates")
def cn_candidates() -> dict:
    """国内宠物候选池（苏宁公开搜索页整理），只做选品展示，不参与三关判定。"""

    return {"products": list_cn_candidates(), "meta": cn_candidate_meta()}


@app.get("/api/candidates")
def candidates(
    site: str = "TH",
    category: str | None = None,
    q: str | None = None,
    limit: int = 500,
) -> dict:
    """真实候选池（Priceza 公开数据），字段已映射成前端形状。"""

    products = attach_links(
        list_market_candidates(site=site, category=category, q=q, limit=limit)
    )
    info = market_meta()
    return {
        "products": products,
        "meta": info,
        "categories": info.get("categories", []),
        "sites": info.get("sites", []),
    }


@app.post("/api/candidates/collect")
def collect_candidates(payload: CandidateCollect) -> dict:
    """按 Shopee 类目榜单或 Priceza 关键词采集候选，合并进本地 JSONL。"""

    if payload.mode == "shopee_category":
        site_code = payload.site.strip().lower()
        if site_code not in shopee_market.SHOPEE_SITES:
            raise HTTPException(status_code=400, detail=f"不支持的站点：{payload.site}")
        if not payload.category_id:
            raise HTTPException(status_code=400, detail="请选择 Shopee 类目")
        if not _candidate_collect_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="已有采集任务在执行，请稍后重试")
        try:
            pages = max(1, min(3, (max(1, min(int(payload.limit or 10), 30)) + 9) // 10))
            rows: list[dict] = []
            for page in range(1, pages + 1):
                result = shopee_market.item_ranking(
                    site_code,
                    int(payload.category_id),
                    level=max(1, min(int(payload.level or 1), 3)),
                    period=3,
                    sort_field=1,
                    page_no=page,
                    page_size=10,
                )
                rows.extend(result.get("data") or [])
            records = map_shopee_items(
                rows, site_code, payload.category or f"类目 {payload.category_id}"
            )
            merged = merge_market_candidates(
                records, label=f"shopee_category:{payload.category_id}"
            )
        except ZhixiaError as exc:
            raise _shopee_error(exc)
        finally:
            _candidate_collect_lock.release()
        return {
            "site": site_code.upper(),
            "mode": "shopee_category",
            "category": payload.category,
            "category_id": payload.category_id,
            **merged,
        }

    site = payload.site.strip().upper()
    if site != "TH":
        raise HTTPException(status_code=400, detail="Priceza 关键词采集目前仅支持泰国站")

    keywords = [item.strip() for item in payload.keywords if item.strip()]
    if not keywords and payload.mode == "category":
        keywords = CATEGORY_KEYWORDS.get(payload.category, [])
    if not keywords:
        raise HTTPException(status_code=400, detail="请至少输入一个关键词")
    if len(keywords) > 5:
        raise HTTPException(status_code=400, detail="单次最多采集 5 个关键词")

    script = Path(__file__).resolve().parents[1] / "scripts" / "collect_priceza.py"
    if not script.exists():
        raise HTTPException(status_code=500, detail="采集脚本不存在")

    if not _candidate_collect_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="已有采集任务在执行，请稍后重试")

    try:
        before_ids = {str(row.get("itemid")) for row in load_market_candidates()}
        command = [
            sys.executable,
            str(script),
            "--merge",
            "--category",
            payload.category or "自定义采集",
            "--limit-pages",
            str(len(keywords)),
        ]
        for keyword in keywords:
            command.extend(["--keyword", keyword])
        try:
            completed = subprocess.run(
                command,
                cwd=str(script.parent.parent),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
            )
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=504, detail="采集超时，请减少关键词后重试")
    finally:
        _candidate_collect_lock.release()

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-500:]
        raise HTTPException(status_code=502, detail=f"采集失败：{detail or 'unknown_error'}")

    rows = load_market_candidates()
    after_ids = {str(row.get("itemid")) for row in rows}
    info = market_meta()
    return {
        "site": site,
        "keywords": keywords,
        "category": payload.category,
        "added": len(after_ids - before_ids),
        "total": len(rows),
        "snapshot_id": info.get("snapshot_id"),
        "version": info.get("version"),
    }


@app.get("/api/candidates/meta")
def candidates_meta() -> dict:
    return market_meta()


CANDIDATE_IMAGE_DIR = Path(__file__).resolve().parents[2] / "data" / "objects" / "candidates"


@app.get("/api/candidates/{candidate_id}")
def candidate_detail(candidate_id: str) -> dict:
    item = get_market_candidate(candidate_id)
    if not item:
        raise HTTPException(status_code=404, detail="候选不存在")
    return item


@app.get("/api/candidates/{candidate_id}/image")
def candidate_image(candidate_id: str) -> FileResponse:
    """代理 Priceza 图片，避免浏览器 hotlink 防盗链导致缩略图加载失败。"""

    item = get_market_candidate(candidate_id)
    if not item or not item.get("image"):
        raise HTTPException(status_code=404, detail="候选图片不存在")
    source_url = str(item["image"])
    parsed = urlparse(source_url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname != "img.priceza.com":
        raise HTTPException(status_code=400, detail="候选图片域名不在白名单")
    CANDIDATE_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    safe_id = candidate_id.replace("/", "_").replace("\\", "_")
    path = CANDIDATE_IMAGE_DIR / f"{safe_id}.jpg"
    if not path.exists():
        try:
            response = httpx.get(
                source_url,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=20,
                follow_redirects=True,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"候选图片下载失败：{type(exc).__name__}") from exc
        path.write_bytes(response.content)
    return FileResponse(path)


@app.get("/api/qualification/queue")
def qualification_queue() -> dict:
    """准入队列：落库共享，判定页与选品页读同一份事实。"""

    rows = list_queue()[:50]
    items: list[dict] = []
    for row in rows:
        qualification = build_qualification(row["candidate_id"])
        if not qualification:
            # 候选快照被清理后，队列里的僵尸记录不再返回
            continue
        items.append(
            {
                **row,
                "product": qualification["product"],
                "overall": qualification["overall"],
                "score": qualification["score"],
                "pendingCount": qualification["pendingCount"],
                "failCount": qualification["failCount"],
                "stage_status": {stage["key"]: stage["status"] for stage in qualification["stages"]},
                "task": qualification["task"],
            }
        )
    return {"queue": items, "total": len(items)}


@app.post("/api/qualification/queue")
def qualification_queue_add(payload: QualificationQueuePayload, request: Request) -> dict:
    user = getattr(request.state, "user", None)
    operator = user["username"] if user else "operator"
    return enqueue(payload.candidate_ids, source=payload.source, operator=operator)


@app.delete("/api/qualification/queue/{candidate_id}")
def qualification_queue_remove(candidate_id: str) -> dict:
    return dequeue(candidate_id)


@app.get("/api/qualification/{candidate_id}")
def qualification(candidate_id: str) -> dict:
    result = build_qualification(candidate_id)
    if not result:
        raise HTTPException(status_code=404, detail="候选不存在")
    return result


@app.get("/api/qualification/{candidate_id}/scorecard")
def qualification_scorecard(candidate_id: str) -> dict:
    result = build_scorecard(candidate_id)
    if not result:
        raise HTTPException(status_code=404, detail="候选不存在")
    return result


@app.post("/api/qualification/{candidate_id}/run")
def qualification_run(candidate_id: str) -> dict:
    result = build_qualification(candidate_id)
    if not result:
        raise HTTPException(status_code=404, detail="候选不存在")
    return result


@app.post("/api/qualification/{candidate_id}/decision")
def qualification_decision(candidate_id: str, payload: CandidateDecisionPayload, request: Request) -> dict:
    if not get_market_candidate(candidate_id):
        raise HTTPException(status_code=404, detail="候选不存在")
    if payload.decision == "approved":
        result = build_qualification(candidate_id) or {}
        if result.get("failCount"):
            raise HTTPException(
                status_code=409,
                detail=f"存在 {result['failCount']} 个阻断项，不能判为合格",
            )
    operator = payload.operator
    user = getattr(request.state, "user", None)
    if user:
        operator = f"{user['username']}({user['role']})"
    return save_decision(candidate_id, payload.decision, payload.reason, operator)


@app.delete("/api/qualification/{candidate_id}/decision")
def qualification_decision_delete(candidate_id: str) -> dict:
    return delete_decision(candidate_id)


@app.post("/api/qualification/{candidate_id}/promote", response_model=TaskOut, status_code=201)
def qualification_promote(candidate_id: str) -> TaskOut:
    """判定通过后建任务，把候选接进内容 → 素材 → 上架主线。"""

    candidate = get_candidate_snapshot(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="候选不存在")
    decision = get_decision(candidate_id)
    if not decision or decision.get("decision") != "approved":
        raise HTTPException(status_code=409, detail="候选尚未通过合格判定，不能进入生产")
    existing = task_for_candidate(candidate_id)
    if existing:
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM listing_task WHERE id = ?", (existing["id"],)).fetchone()
        if row is not None:
            return row_to_task(row)
    is_cn = candidate.get("site") == "CN"
    return create_task(
        TaskCreate(
            candidate_id=candidate_id,
            platform="shopee" if is_cn else "tiktok_shop",
            site=candidate.get("site") or "TH",
            locale="zh-CN" if is_cn else "th-TH",
            category=candidate.get("category") or "家居收纳",
            mode="NEW_PRODUCT",
            product_name=candidate.get("title"),
        )
    )


@app.post("/api/tasks", response_model=TaskOut, status_code=201)
def create_task(payload: TaskCreate) -> TaskOut:
    task_id = "task_" + uuid.uuid4().hex[:12]
    timestamp = now_iso()
    candidate = None
    if payload.candidate_id:
        candidate = get_candidate_snapshot(payload.candidate_id)
        if candidate is None:
            raise HTTPException(status_code=404, detail="candidate_not_found")
    if payload.material_asset_id:
        asset = graph_repo.get_material_asset(payload.material_asset_id)
        if asset is None:
            raise HTTPException(status_code=404, detail="material_asset_not_found")
        base = dict(candidate or {})
        base.update(
            {
                "id": base.get("id") or f"mat_{payload.material_asset_id}",
                "title": payload.product_name or base.get("title") or asset.get("id"),
                "source": "MATERIAL_LIBRARY",
                "material_id": payload.material_asset_id,
                "product_id": asset.get("product_id"),
            }
        )
        candidate = base
    product_name = payload.product_name or (candidate.get("title") if candidate else None)
    site = (candidate.get("site") if candidate else None) or payload.site
    category = payload.category
    if candidate and category in {"home", "", "general"}:
        category = candidate.get("category") or category
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO listing_task (
                id, platform, site, locale, category, mode, data_source, product_name,
                competitor_asins_json, candidate_json, status, current_node, content_revision,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CREATED', 'CREATED', 0, ?, ?)
            """,
            (
                task_id,
                payload.platform,
                site,
                payload.locale,
                category,
                payload.mode,
                payload.data_source,
                product_name,
                json.dumps(payload.competitor_asins, ensure_ascii=False),
                json.dumps(candidate, ensure_ascii=False) if candidate else None,
                timestamp,
                timestamp,
            ),
        )
        row = conn.execute("SELECT * FROM listing_task WHERE id = ?", (task_id,)).fetchone()
    return row_to_task(row)


@app.get("/api/tasks", response_model=list[TaskOut])
def list_tasks(response: Response, limit: int = 50, offset: int = 0, keyword: str = "") -> list[TaskOut]:
    """任务列表：limit/offset 分页，总量放在 X-Total-Count 头里。"""

    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    with get_conn() as conn:
        term = keyword.strip()
        where = " WHERE instr(lower(product_name), lower(?)) > 0" if term else ""
        params = (term,) if term else ()
        total = conn.execute("SELECT COUNT(*) FROM listing_task" + where, params).fetchone()[0]
        rows = conn.execute(
            "SELECT * FROM listing_task" + where + " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Limit"] = str(limit)
    response.headers["X-Offset"] = str(offset)
    return [row_to_task(row) for row in rows]


@app.get("/api/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: str) -> TaskOut:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM listing_task WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    return row_to_task(row)


@app.post("/api/tasks/{task_id}/cancel", response_model=TaskOut)
def cancel_task(task_id: str) -> TaskOut:
    """取消任务：取消后不能再运行或恢复 Gate，记录保留。"""

    existing = graph_repo.get_task(task_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    try:
        task = graph_repo.cancel_task(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if task is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    if existing["status"] != "CANCELLED":
        graph_repo.record_event(
            task_id, "task", "TASK_CANCELLED", "CANCELLED", output_summary="manual cancel"
        )
    row = graph_repo.get_task(task_id)
    return row_to_task(row)


@app.delete("/api/tasks/{task_id}", status_code=204)
def delete_task(task_id: str):
    """删除任务、明细数据和 Checkpoint；运行中的任务必须先取消或等待结束。"""

    try:
        deleted = graph_repo.delete_task_cascade(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="task_not_found")
    get_service().purge(task_id)
    return Response(status_code=204)


@app.post("/api/tasks/{task_id}/run")
def run_task(task_id: str) -> dict:
    """首次运行到 G1；重复调用只返回当前状态，不重跑链路。"""

    try:
        with task_lock(task_id, "run"):
            return get_service().start(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="task_not_found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"run_failed: {exc}")


@app.post("/api/tasks/{task_id}/gates/{gate_code}/resume")
def resume_gate(
    task_id: str,
    gate_code: Literal["G1", "G2", "G3", "G4"],
    payload: GateResumePayload,
    request: Request,
) -> dict:
    """恢复当前 Gate；重复提交同一动作返回当前状态，不重复执行。

    审批人一律取登录身份，不信任请求体里的 operator，避免冒签；
    G4 内容审核属于把关环节，只允许 REVIEWER / ADMIN 操作。
    """

    if payload.gate_code != gate_code:
        raise HTTPException(status_code=400, detail="gate_code_mismatch")

    user = getattr(request.state, "user", None)
    if settings.auth_enabled:
        if user is None:
            raise HTTPException(status_code=401, detail="未登录或登录已过期")
        allowed = GATE_ROLES[gate_code]
        if user["role"] not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"{gate_code} 需要 {'/'.join(allowed)} 角色，当前角色 {user['role']}",
            )
        payload = payload.model_copy(
            update={"operator": f"{user['username']}({user['role']})"}
        )

    try:
        with task_lock(task_id, f"gate {gate_code}"):
            result = get_service().resume(task_id, gate_code, payload)
    except KeyError:
        raise HTTPException(status_code=404, detail="task_not_found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"resume_failed: {exc}")

    logger.info(
        "gate_resumed",
        extra={
            "event": "gate_resumed",
            "path": f"/api/tasks/{task_id}/gates/{gate_code}",
            "status": 200,
            "user": (user or {}).get("username"),
        },
    )
    return result


@app.get("/api/tasks/{task_id}/state")
def get_task_state(task_id: str) -> dict:
    """返回当前状态、等待中的 Gate 和 Checkpointer 里的 State。"""

    try:
        return get_service().get_state(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="task_not_found")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"state_failed: {exc}")


@app.get("/api/tasks/{task_id}/events")
def get_task_events(task_id: str, limit: int = 100) -> dict:
    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    return {"events": list_events(task_id, limit)}


@app.get("/api/tasks/{task_id}/evidence")
def get_task_evidence(task_id: str) -> dict:
    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    return {"evidence": graph_repo.get_evidence_for_task(task_id)}


@app.get("/api/tasks/{task_id}/package")
def export_package(task_id: str, format: Literal["json", "markdown"] = "json") -> dict:
    """导出内容包：JSON 或 Markdown。"""

    try:
        with task_lock(task_id, "导出内容包"):
            workflow = get_service().get_state(task_id)
            if not workflow["can_export"]:
                raise HTTPException(status_code=409, detail="当前 Listing 版本通过 G4 人工终审后才能导出内容包")
            return build_package(task_id, workflow["state"], format)
    except KeyError:
        raise HTTPException(status_code=404, detail="task_not_found")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"package_failed: {exc}")


@app.post("/api/media/tasks", status_code=201)
def create_media_task_endpoint(payload: MediaTaskCreate) -> dict:
    try:
        return create_media_pipeline(payload.asset_id, payload.simulate_fail_step)
    except KeyError:
        raise HTTPException(status_code=404, detail="asset_not_found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/media/tasks/{task_id}")
def get_media_task_endpoint(task_id: str) -> dict:
    try:
        return get_media_pipeline(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="media_task_not_found")


@app.post("/api/media/tasks/{task_id}/run")
def run_media_task_endpoint(task_id: str) -> dict:
    try:
        return run_media_pipeline(task_id, resume=False)
    except KeyError:
        raise HTTPException(status_code=404, detail="media_task_not_found")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"media_run_failed: {exc}")


@app.post("/api/media/tasks/{task_id}/resume")
def resume_media_task_endpoint(task_id: str) -> dict:
    try:
        return run_media_pipeline(task_id, resume=True)
    except KeyError:
        raise HTTPException(status_code=404, detail="media_task_not_found")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"media_resume_failed: {exc}")


@app.post("/api/tasks/{task_id}/materials/{need_id}/regenerate")
def regenerate_material(task_id: str, need_id: str) -> dict:
    """单 need 重试：只更新该 need 的素材，不影响其他成功素材。"""

    try:
        state = get_service().get_state(task_id)["state"]
        draft_raw = state.get("listing_draft")
        if not draft_raw:
            raise HTTPException(status_code=409, detail="listing_not_ready")
        draft = ListingDraft.model_validate(draft_raw)
        brief = state.get("product_brief") or {}
        match = regenerate_need(
            task_id=task_id,
            need_id=need_id,
            product_id=state.get("product_id"),
            draft=draft,
            content_revision=int(state.get("content_revision") or 1),
            product_name=brief.get("product_name"),
            spec_table=brief.get("spec_table"),
        )
        return {"task_id": task_id, "need_id": need_id, "match": match.model_dump(mode="json")}
    except HTTPException:
        raise
    except KeyError:
        raise HTTPException(status_code=404, detail="task_not_found")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"regenerate_failed: {exc}")


OBJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "objects"

MATERIAL_MEDIA_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".json": "application/json",
}


def _material_asset_payload(asset: dict | None) -> dict | None:
    """素材资产 → 前端结构：补 tags、可访问 URL 与文件是否存在。"""

    if not asset:
        return None
    try:
        tags = json.loads(asset.get("tags_json") or "[]")
    except Exception:
        tags = []
    object_key = str(asset.get("object_key") or "")
    path = OBJECTS_DIR / object_key
    return {
        "id": asset.get("id"),
        "product_id": asset.get("product_id"),
        "asset_type": asset.get("asset_type"),
        "object_key": object_key,
        "width": asset.get("width"),
        "height": asset.get("height"),
        "tags": tags,
        "index_status": asset.get("index_status"),
        "url": f"/api/materials/{asset.get('id')}/file" if path.is_file() else None,
    }


@app.get("/api/materials")
def list_materials(product_id: str = "") -> dict:
    """素材库资产列表；按 product_id 过滤时只返回该商品素材。"""

    assets = [item for item in graph_repo.get_materials()]
    if product_id:
        assets = [item for item in assets if item.get("product_id") == product_id]
    return {"assets": [_material_asset_payload(item) for item in assets]}


@app.get("/api/rules")
def list_rules(platform: str = "") -> dict:
    """平台规则库：来自 compliance_rule 表，可按平台过滤。"""

    rows = graph_repo.list_compliance_rules(platform or None)
    enforced = set(listing_lint.applied_rules(rows)) | set(image_lint.applied_rule_ids(rows))
    return {
        "count": len(rows),
        "platforms": sorted({row["platform"] for row in rows}),
        "rules": [
            {
                "id": row["id"],
                "platform": row["platform"],
                "type": row["rule_type"],
                "value": row["value"],
                "statement": row["statement"],
                "source": row["source"],
                "verified_at": row["verified_at"],
                "version": row["version"],
                "enforced": str(row["id"]) in enforced,
            }
            for row in rows
        ],
    }


@app.get("/api/materials/{asset_id}/file")
def material_asset_file(asset_id: str) -> FileResponse:
    asset = graph_repo.get_material_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="素材不存在")
    path = (OBJECTS_DIR / str(asset.get("object_key") or "")).resolve()
    if OBJECTS_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="素材文件不存在")
    return FileResponse(path, media_type=MATERIAL_MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream"))


@app.get("/api/tasks/{task_id}/materials")
def task_materials(task_id: str) -> dict:
    """任务素材 need + 匹配结果 + 素材库，供素材库页按 ?task= 消费。"""

    task = graph_repo.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task_not_found")

    try:
        values = get_service().get_state(task_id)["state"]
    except KeyError:
        values = {}
    except Exception:
        values = {}

    revision = int(values.get("content_revision") or task.get("content_revision") or 1)
    product_id = values.get("product_id")

    need_rows = graph_repo.list_material_needs(task_id)
    if need_rows:
        latest = max(int(row.get("content_revision") or 0) for row in need_rows)
        need_rows = [row for row in need_rows if int(row.get("content_revision") or 1) == latest]

    matches: list[dict] = []
    state_matches = values.get("material_matches") or []
    if state_matches:
        for item in state_matches:
            matches.append(
                {
                    "need_id": item.get("need_id"),
                    "asset_type": item.get("asset_type"),
                    "material_id": item.get("material_id"),
                    "rerank_score": item.get("rerank_score"),
                    "status": item.get("status"),
                    "candidates": item.get("candidates") or [],
                }
            )
    else:
        for row in graph_repo.list_material_matches(task_id):
            try:
                payload = json.loads(row.get("payload_json") or "{}")
            except Exception:
                payload = {}
            matches.append(
                {
                    "need_id": row.get("need_id"),
                    "asset_type": row.get("asset_type"),
                    "material_id": row.get("material_id"),
                    "rerank_score": row.get("rerank_score"),
                    "status": row.get("status"),
                    "candidates": payload.get("candidates") or [],
                }
            )

    cache: dict[str, dict | None] = {}

    def asset_of(material_id: str | None) -> dict | None:
        if not material_id:
            return None
        if material_id not in cache:
            cache[material_id] = _material_asset_payload(graph_repo.get_material_asset(material_id))
        return cache[material_id]

    for match in matches:
        match["asset"] = asset_of(match.get("material_id"))
        for candidate in match["candidates"]:
            candidate["asset"] = asset_of(candidate.get("material_id"))

    reviews = {
        row["need_id"]: {
            "status": row.get("status"),
            "material_id": row.get("material_id"),
            "reviewer": row.get("reviewer"),
            "note": row.get("note"),
            "updated_at": row.get("updated_at"),
        }
        for row in graph_repo.list_material_reviews(task_id)
    }
    for match in matches:
        match["review"] = reviews.get(match.get("need_id"))

    library = [item for item in (_material_asset_payload(row) for row in graph_repo.get_materials()) if item]
    used_ids = {match.get("material_id") for match in matches if match.get("material_id")}
    if product_id:
        scoped = [
            item
            for item in library
            if item.get("product_id") == product_id
            and (item.get("asset_type") != "GENERATED_IMAGE" or item["id"] in used_ids)
        ]
        if scoped:
            library = scoped
    library_ids = {item["id"] for item in library}
    for missing_id in used_ids - library_ids:
        asset = asset_of(missing_id)
        if asset:
            library.append(asset)

    needs = [
        {
            "need_id": row.get("need_id"),
            "excerpt": row.get("excerpt"),
            "query": row.get("query"),
            "status": row.get("status"),
            "content_revision": row.get("content_revision"),
        }
        for row in need_rows
    ]
    if not needs:
        needs = [
            {
                "need_id": match.get("need_id"),
                "excerpt": "",
                "query": "",
                "status": "ANALYZED",
                "content_revision": revision,
            }
            for match in matches
        ]

    listing_images = [
        {**image, "asset": asset_of(image.get("asset_id"))}
        for image in graph_repo.list_task_images(task_id)
    ]

    review_summary = {
        "total": len(needs),
        "approved": sum(1 for need in needs if reviews.get(need["need_id"], {}).get("status") == "APPROVED"),
        "rejected": sum(1 for need in needs if reviews.get(need["need_id"], {}).get("status") == "REJECTED"),
        "pending": sum(1 for need in needs if need["need_id"] not in reviews),
    }
    advice_state = {"material_matches": matches, "review_summary": review_summary}

    return {
        "task_id": task_id,
        "task": task,
        "product_id": product_id,
        "content_revision": revision,
        "material_task_id": values.get("material_task_id") or f"mt_{task_id}_r{revision}",
        "needs": needs,
        "matches": matches,
        "library": library,
        "listing_images": listing_images,
        "advice": material_advice.advise(
            advice_state, cache_key=f"material:{task_id}:{revision}:{len(matches)}"
        ),
        "review_summary": review_summary,
    }


class MaterialDecisionPayload(BaseModel):
    status: Literal["approved", "rejected"]
    material_id: str | None = None
    note: str = ""
    reviewer: str = "operator"


@app.post("/api/tasks/{task_id}/materials/{need_id}/decision")
def decide_material(task_id: str, need_id: str, payload: MaterialDecisionPayload) -> dict:
    """人工确认素材：合格 / 不合格，回写到任务素材确认记录。"""

    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")

    material_id = payload.material_id
    if not material_id:
        try:
            state = get_service().get_state(task_id)["state"]
        except Exception:
            state = {}
        for item in state.get("material_matches") or []:
            if item.get("need_id") == need_id:
                material_id = item.get("material_id")
                break
        if not material_id:
            rows = [row for row in graph_repo.list_material_matches(task_id) if row.get("need_id") == need_id]
            if rows:
                material_id = rows[-1].get("material_id")

    if payload.status == "approved" and not material_id:
        raise HTTPException(status_code=409, detail="need_has_no_material")

    review = {
        "id": f"mreview_{task_id}_{need_id}",
        "task_id": task_id,
        "need_id": need_id,
        "material_id": material_id,
        "status": "APPROVED" if payload.status == "approved" else "REJECTED",
        "reviewer": (payload.reviewer or "operator").strip()[:80] or "operator",
        "note": (payload.note or "").strip()[:500],
    }
    graph_repo.upsert_material_review(review)
    graph_repo.record_event(
        task_id,
        "material_review",
        "MATERIAL_REVIEW",
        "SUCCESS",
        output_summary=f"{need_id}:{review['status']}",
    )
    return {"task_id": task_id, "need_id": need_id, "review": review}


@app.delete("/api/tasks/{task_id}/materials/{need_id}/decision")
def revoke_material_decision(task_id: str, need_id: str) -> dict:
    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    graph_repo.delete_material_review(task_id, need_id)
    return {"task_id": task_id, "need_id": need_id, "revoked": True}


class BriefUpdatePayload(BaseModel):
    """G2 人工改价/改卖点；只允许改这几项，规格与成本仍由规则产出。"""

    target_price: float | None = Field(default=None, gt=0)
    target_margin: float | None = Field(default=None, ge=0, le=1)
    core_selling_point: str | None = Field(default=None, min_length=1, max_length=300)
    secondary_points: list[str] | None = Field(default=None, min_length=3, max_length=5)
    supplier_id: str | None = Field(default=None, min_length=1, max_length=64)
    reason: str = Field(default="", max_length=200)


@app.put("/api/tasks/{task_id}/brief")
def update_task_brief(task_id: str, payload: BriefUpdatePayload, request: Request) -> dict:
    """人工修改产品方案：校验后写回图状态，版本 +1，仍由 G2 确认放行。"""

    user = getattr(request.state, "user", None)
    if settings.auth_enabled:
        if user is None:
            raise HTTPException(status_code=401, detail="未登录或登录已过期")
        allowed = GATE_ROLES["G2"]
        if user["role"] not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"修改产品方案需要 {'/'.join(allowed)} 角色，当前角色 {user['role']}",
            )
    operator = (user or {}).get("display_name") or (user or {}).get("username") or "workbench"

    with task_lock(task_id, "方案编辑"):
        if graph_repo.get_task(task_id) is None:
            raise HTTPException(status_code=404, detail="task_not_found")
        current = get_service().get_state(task_id)
        if (current.get("gate") or {}).get("code") != "G2":
            raise HTTPException(status_code=409, detail="只有在 G2 等待确认时才能修改产品方案")
        brief_raw = current["state"].get("product_brief")
        if not brief_raw:
            raise HTTPException(status_code=409, detail="product_brief_not_ready")

        updates = payload.model_dump(exclude_none=True)
        updates.pop("reason", None)
        if "secondary_points" in updates:
            updates["secondary_points"] = [
                str(item).strip() for item in updates["secondary_points"] if str(item).strip()
            ]

        # 换供应商：按同一套公式重算成本表、盈亏平衡、毛利、MOQ 与交期
        comparison_raw = current["state"].get("supplier_comparison") or {}
        comparison_updates: dict[str, Any] = {}
        supplier_id = updates.pop("supplier_id", None)
        if supplier_id:
            quotes = comparison_raw.get("quotes") or []
            quote = next(
                (item for item in quotes if item.get("supplier_id") == supplier_id), None
            )
            if quote is None:
                raise HTTPException(status_code=422, detail="supplier_id 不在本次比价里")
            try:
                updates.update(product_strategy.reprice_with_supplier(brief_raw, quote))
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            comparison_updates = {
                "recommended_supplier_id": supplier_id,
                "reason": (
                    f"人工改用 {quote.get('name')}：报价+运费 "
                    f"{float(quote['price']) + float(quote['shipping_cost']):.2f} "
                    f"{quote.get('currency') or 'CNY'}，MOQ {quote['moq']}，"
                    f"交期 {quote['lead_time_days']} 天。"
                ),
            }

        if not updates:
            raise HTTPException(status_code=400, detail="empty_update")

        # 只改价、没手动改毛利时，固定成本不动、佣金/广告/退货按新价重算
        if "target_price" in updates and "target_margin" not in updates:
            price = float(updates["target_price"])
            if price > 0:
                try:
                    updates.update(product_strategy.reprice_target(brief_raw, price))
                except ValueError as exc:
                    raise HTTPException(status_code=422, detail=str(exc)) from exc

        merged = {**brief_raw, **updates, "version": int(brief_raw.get("version") or 1) + 1}
        try:
            brief = ProductBrief.model_validate(merged)
        except ValidationError as exc:
            first = exc.errors()[0] if exc.errors() else {}
            raise HTTPException(
                status_code=422,
                detail=f"方案校验失败：{first.get('msg', '字段不合法')}",
            ) from exc

        next_values: dict[str, Any] = {"product_brief": brief.model_dump(mode="json")}
        if comparison_updates:
            next_values["supplier_comparison"] = {**comparison_raw, **comparison_updates}
        get_service().update_values(task_id, next_values)
        after = brief.model_dump(mode="json")
        changed_fields = sorted(
            key
            for key in after
            if key != "version" and brief_raw.get(key) != after.get(key)
        )
        graph_repo.record_brief_history(
            task_id,
            int(brief.version),
            brief_raw,
            after,
            changed_fields,
            operator,
            payload.reason,
        )
        graph_repo.record_event(
            task_id,
            "gate_g2",
            "BRIEF_UPDATED",
            "WAITING_GATE",
            output_summary=f"by {operator}：{payload.reason or 'G2 人工修改方案'}",
        )
        return get_service().get_state(task_id)


@app.get("/api/tasks/{task_id}/brief/history")
def get_brief_history(task_id: str, limit: int = 20) -> list[dict]:
    """方案编辑历史：每次编辑的前后快照，用于对比与回填。"""

    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    return graph_repo.list_brief_history(task_id, limit)


@app.get("/api/tools")
def list_tools() -> dict:
    """当前可被 Agent 调用的工具 schema（JSON Schema 参数）。"""

    return {"tools": [*TOOL_SCHEMAS, *LISTING_TOOL_SCHEMAS, *COMPLIANCE_TOOL_SCHEMAS]}


@app.get("/api/tasks/{task_id}/brief/advice")
def get_brief_advice(task_id: str) -> dict:
    """G2 方案建议：规则兜底，配置模型时由模型生成并经字段校验。"""

    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    state = get_service().get_state(task_id)["state"]
    brief = state.get("product_brief")
    if not brief:
        raise HTTPException(status_code=409, detail="product_brief_not_ready")
    return brief_advice.advise(
        brief,
        state.get("supplier_comparison"),
        cache_key=f"{task_id}:{brief.get('version')}",
    )


@app.get("/api/tasks/{task_id}/gate-advice")
def get_gate_advice(task_id: str) -> dict:
    """G1/G3/G4 的 Gate 建议：规则兜底，配置模型时由模型生成并经字段校验。"""

    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    state = get_service().get_state(task_id)
    gate = (state.get("gate") or {}).get("code")
    if not gate:
        return {"gate": None, "source": "rule", "model": None, "items": []}
    values = state["state"]
    pending: list[str] = []
    if gate == "G3":
        reviews = {
            row["need_id"]: row.get("status") for row in graph_repo.list_material_reviews(task_id)
        }
        pending = [
            match.get("need_id")
            for match in values.get("material_matches") or []
            if reviews.get(match.get("need_id")) != "APPROVED"
        ]
    review_run_id = (values.get("compliance_report") or {}).get("review_run_id")
    open_errors = graph_repo.count_open_error_issues(task_id, review_run_id) if gate == "G4" else 0
    cache_key = f"gate:{task_id}:{gate}:{len(pending)}:{open_errors}:{values.get('content_revision') or 0}"
    return gate_advice.advise(values, gate, pending, open_errors, cache_key=cache_key)


@app.post("/api/tasks/{task_id}/content/preview")
def preview_task_content(task_id: str) -> dict:
    from .services.listing_preview import generate

    task = graph_repo.get_task(task_id)
    if not task:
        raise HTTPException(404, "task_not_found")
    if task["status"] in ("CANCELLED", "REJECTED"):
        raise HTTPException(409, "已取消或拒绝的任务不能生成文案")
    state = get_service().get_state(task_id)["state"]
    draft = state.get("listing_draft")
    if not draft:
        raise HTTPException(409, "请先在任务中完成商品方案确认")
    try:
        return generate(state.get("product_brief") or {}, draft)
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from exc


class ContentUpdatePayload(BaseModel):
    expected_revision: int | None = None
    title: str | None = None
    bullet_points: list[str] | None = None
    description: str | None = None
    search_terms: str | None = None
    a_plus_outline: list[str] | None = None


@app.put("/api/tasks/{task_id}/content")
def update_task_content(task_id: str, payload: ContentUpdatePayload) -> dict:
    """人工编辑 Listing 文案：升版本、重跑 lint，并写回任务状态。"""

    with task_lock(task_id, "内容编辑"):
        return _update_task_content(task_id, payload)


def _update_task_content(task_id: str, payload: ContentUpdatePayload) -> dict:
    task = graph_repo.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    if task["status"] in ("CANCELLED", "REJECTED"):
        raise HTTPException(status_code=409, detail="已取消或拒绝的任务不能编辑内容")
    state = get_service().get_state(task_id)["state"]
    draft_raw = state.get("listing_draft")
    if not draft_raw:
        raise HTTPException(status_code=409, detail="listing_not_ready")
    draft = ListingDraft.model_validate(draft_raw)

    if payload.expected_revision is not None and payload.expected_revision != draft.content_revision:
        raise HTTPException(409, "文案已有新版本，请先复制修改内容，再刷新后对照编辑")
    updates = payload.model_dump(exclude_none=True, exclude={"expected_revision"})
    if not updates:
        raise HTTPException(status_code=400, detail="empty_update")

    title = str(updates.get("title", draft.title) or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="title_required")
    bullet_points = [
        str(item).strip() for item in updates.get("bullet_points", draft.bullet_points) if str(item).strip()
    ]
    description = str(updates.get("description", draft.description) or "").strip()
    search_terms = str(updates.get("search_terms", draft.search_terms) or "").strip()
    a_plus_outline = [
        str(item).strip() for item in updates.get("a_plus_outline", draft.a_plus_outline) if str(item).strip()
    ]

    brief_raw = state.get("product_brief")
    brief = ProductBrief.model_validate(brief_raw) if brief_raw else None

    revision = int(draft.content_revision or state.get("content_revision") or 1) + 1
    next_draft = draft.model_copy(
        update={
            "draft_id": f"draft_{task_id}_r{revision}",
            "content_revision": revision,
            "title": title,
            "bullet_points": bullet_points,
            "description": description,
            "search_terms": search_terms,
            "a_plus_outline": a_plus_outline,
            "lint_issues": [],
            "status": "READY_FOR_REVIEW",
        }
    )

    issues = []
    if brief is not None:
        product_id = (state.get("selected_opportunity") or {}).get("product_id") or "prod_box_001"
        candidate = state.get("candidate")
        keywords = list((candidate or {}).get("keywords") or [])
        if not keywords:
            keywords = graph_repo.get_keywords(product_id)
        rules = graph_repo.get_compliance_rules(brief.platform)
        if keywords:
            plan = keyword_research.plan(keywords)
            issues.extend(listing_lint.check(next_draft, rules, plan, brief.target_locale))
        issues.extend(spec_consistency.check(next_draft, brief.spec_table))

    has_error = any(issue.level == "ERROR" for issue in issues)
    next_draft = next_draft.model_copy(
        update={"lint_issues": issues, "status": "LINT_FAILED" if has_error else "READY_FOR_REVIEW"}
    )
    next_draft = ListingDraft.model_validate(next_draft.model_dump())

    graph_repo.upsert_listing_draft(next_draft.model_dump(mode="json"))

    # 内容改版即视为审核过期：旧合规报告只覆盖旧版本，任务退回待审核
    stale_report = dict(state.get("compliance_report") or {})
    if stale_report:
        stale_report.update(
            {
                "stale": True,
                "stale_since": now_iso(),
                "stale_reason": f"内容已更新到 r{revision}，原报告对应 r{stale_report.get('content_revision')}",
            }
        )
    state_updates = {
        "listing_draft": next_draft.model_dump(mode="json"),
        "content_revision": revision,
        "review_status": "STALE",
        "status": "REVIEW_STALE",
        "current_node": "review_stale",
    }
    if stale_report:
        state_updates["compliance_report"] = stale_report
    get_service().update_values(task_id, state_updates)
    graph_repo.update_task_revision(task_id, revision)
    graph_repo.update_task(task_id, "REVIEW_STALE", "review_stale")
    graph_repo.record_event(
        task_id,
        "content_edit",
        "CONTENT_EDITED",
        "SUCCESS",
        output_summary=f"r{revision} lint={len(issues)} review=stale",
    )
    return {
        "task_id": task_id,
        "content_revision": revision,
        "draft": next_draft.model_dump(mode="json"),
        "review_status": "STALE",
        "task_status": "REVIEW_STALE",
    }


@app.post("/api/tasks/{task_id}/re-review")
def rereview_task(task_id: str) -> dict:
    """重新进入审核流程，等待当前版本所需的人工确认。"""

    try:
        with task_lock(task_id, "重新审核"):
            workflow = get_service().rereview(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="task_not_found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    values = workflow["state"]
    return {
        "task_id": task_id,
        "status": workflow["status"],
        "gate": workflow["gate"],
        "review_status": values.get("review_status"),
        "report": values.get("compliance_report") or {},
        "issues": values.get("review_issues") or [],
        "draft": values.get("listing_draft"),
    }


class AmazonRunLinkPayload(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)
    title: str = ""
    package_id: str | None = None


@app.post("/api/tasks/{task_id}/amazon-runs")
def link_amazon_run(task_id: str, payload: AmazonRunLinkPayload) -> dict:
    """把 Amazon 上架包运行记录回写到任务状态，供任务详情追踪。"""

    task = graph_repo.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    record = {
        "run_id": payload.run_id,
        "title": payload.title or task.get("product_name") or "",
        "package_id": payload.package_id or payload.run_id,
        "linked_at": now_iso(),
        "source": "AMAZON_BUILD",
    }
    get_service().update_values(task_id, {"amazon_run": record})
    graph_repo.record_event(
        task_id,
        "amazon_build",
        "AMAZON_RUN_LINKED",
        "SUCCESS",
        output_summary=payload.run_id,
    )
    return {"task_id": task_id, "amazon_run": record}


@app.delete("/api/tasks/{task_id}/amazon-runs")
def unlink_amazon_run(task_id: str) -> dict:
    if graph_repo.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    get_service().update_values(task_id, {"amazon_run": None})
    return {"task_id": task_id, "unlinked": True}


def _limit(value: int, default: int = 20, maximum: int = 100) -> int:
    return max(1, min(int(value or default), maximum))


@app.get("/api/mcp/products")
def mcp_products(query: str = "", limit: int = 10) -> dict:
    rows = graph_repo.get_products()
    keyword = query.strip().lower()
    if keyword:
        rows = [
            row for row in rows
            if keyword in (row.get("name") or "").lower()
            or keyword in (row.get("brand") or "").lower()
            or keyword in (row.get("category") or "").lower()
        ]
    rows = rows[: _limit(limit, 10)]
    for row in rows:
        try:
            row["attributes"] = json.loads(row.pop("attributes_json") or "{}")
        except Exception:
            row["attributes"] = {}
    return {"products": rows, "count": len(rows)}


@app.get("/api/mcp/competitors")
def mcp_competitors(product_id: str) -> dict:
    rows = graph_repo.get_competitors(product_id)
    for row in rows:
        try:
            row["bullets"] = json.loads(row.pop("bullets_json") or "[]")
        except Exception:
            row["bullets"] = []
    return {"product_id": product_id, "competitors": rows, "count": len(rows)}


@app.get("/api/mcp/reviews")
def mcp_reviews(product_id: str, limit: int = 20) -> dict:
    rows = graph_repo.get_reviews_for_product(product_id)[: _limit(limit)]
    return {"product_id": product_id, "reviews": rows, "count": len(rows)}


@app.get("/api/mcp/suppliers")
def mcp_suppliers(product_name: str = "") -> dict:
    rows = graph_repo.get_supplier_quotes_all()
    keyword = product_name.strip().lower()
    if keyword:
        rows = [row for row in rows if keyword in (row.get("product_name") or "").lower()]
    return {"suppliers": rows, "count": len(rows)}


@app.get("/api/mcp/platform-rules")
def mcp_platform_rules(platform: str = "amazon", rule_type: str = "") -> dict:
    rows = graph_repo.get_compliance_rules(platform)
    if rule_type:
        rows = [row for row in rows if row.get("rule_type") == rule_type]
    return {"platform": platform, "rules": rows, "count": len(rows)}


@app.post("/api/mcp/listing-validate")
def mcp_listing_validate(payload: McpListingValidate) -> dict:
    bullets = list(payload.bullet_points[:5])
    while len(bullets) < 5:
        bullets.append("")
    draft = ListingDraft(
        draft_id="mcp_validate",
        task_id="mcp_validate",
        content_revision=1,
        platform=payload.platform,  # type: ignore[arg-type]
        locale=payload.locale or "en-US",
        title=payload.title or "-",
        bullet_points=bullets,
        description="validation",
        search_terms=payload.search_terms,
        claims=[],
        lint_issues=[],
        status="DRAFT",
    )
    rules = graph_repo.get_compliance_rules(payload.platform)
    plan = KeywordPlan(primary=[], secondary=[], long_tail=[], all_keywords=[])
    issues = listing_lint.check(draft, rules, plan)
    if payload.spec_table:
        issues.extend(spec_consistency.check(draft, payload.spec_table))
    return {
        "passed": not any(issue.level == "ERROR" for issue in issues),
        "issues": [issue.model_dump(mode="json") for issue in issues],
    }


def _platform_error(exc: McpClientError) -> HTTPException:
    return HTTPException(status_code=502, detail=f"mcp_platform_unavailable: {exc}")


def _shopee_error(exc: ZhixiaError) -> HTTPException:
    if settings.external_fallback:
        return HTTPException(
            status_code=503,
            detail={
                "code": "ZHIXIA_UNAVAILABLE",
                "degraded": True,
                "message": f"知虾暂不可用，市场数据无法加载（降级模式）：{exc}",
            },
        )
    return HTTPException(status_code=502, detail=f"zhixia_unavailable: {exc}")


@app.get("/api/system/models")
def system_models() -> dict:
    """每个 Agent / 建议层当前使用的模型与配置来源，便于排查和演示。"""

    return {"models": llm_module.describe_all()}


@app.get("/api/system/dependencies")
def system_dependencies() -> dict:
    """外部依赖总览：哪些可用、哪些降级，前端据此显示提示条而不是整页报错。"""

    from .services import upstream
    from .services.zhixia import get_zhixia_client

    zhixia_config = upstream.current("zhixia")
    amazon_config = upstream.current("amazon")
    zhixia_ready = bool(settings.zhixia_enabled and get_zhixia_client().configured)
    amazon_ready = bool(
        settings.amazon_enabled and amazon_config.base_url and amazon_config.api_key
    )
    model_status = llm_module.describe()
    return {
        "fallback_mode": settings.external_fallback,
        "dependencies": [
            {
                "name": "llm",
                "ready": model_status["mode"] == "mock" or model_status["available"],
                "mode": model_status["mode"],
                "model": model_status["model"],
                "source": model_status["source"],
                "detail": (
                    "mock 模式不请求外网"
                    if model_status["mode"] == "mock"
                    else (
                        "模型配置来自 MCP 管理台"
                        if model_status["source"] == "platform"
                        else "模型配置回退 .env"
                    )
                ),
            },
            {
                "name": "zhixia",
                "ready": zhixia_ready,
                "enabled": settings.zhixia_enabled,
                "source": zhixia_config.source,
                "detail": "已配置知虾 MCP Key" if zhixia_ready else "未配置 Key 或已关闭",
            },
            {
                "name": "amazon",
                "ready": amazon_ready,
                "enabled": settings.amazon_enabled,
                "source": amazon_config.source,
                "detail": "已配置 Amazon 上游" if amazon_ready else "未配置上游 Key 或已关闭",
            },
        ],
    }


@app.get("/api/shopee/status")
def shopee_status() -> dict:
    """知虾接入状态：仅暴露配置来源与地址，不返回密钥。"""

    from .services import upstream
    from .services.zhixia import get_zhixia_client

    config = upstream.current("zhixia")
    return {
        "configured": get_zhixia_client().configured,
        "source": config.source,
        "base_url": config.base_url,
        "synced_at": config.synced_at,
        "sites": list(shopee_market.SHOPEE_SITES),
        "languages": sorted(shopee_market.LANGUAGES),
        "default_date": shopee_market.latest_date(),
    }


@app.post("/api/shopee/refresh")
def shopee_refresh() -> dict:
    """强制重新拉取 MCP 管理台上的上游配置。"""

    from .services import upstream
    from .services.zhixia import get_zhixia_client

    upstream.invalidate("zhixia")
    config = upstream.current("zhixia", force=True)
    return {
        "source": config.source,
        "base_url": config.base_url,
        "configured": get_zhixia_client().configured,
        "synced_at": config.synced_at,
    }


@app.get("/api/amazon/market/status")
def amazon_market_status() -> dict:
    """Amazon 上游接入状态：来源、地址和是否配置 Key。"""

    from .services import upstream

    config = upstream.current("amazon")
    return {
        "provider": "canopy",
        "configured": bool(config.base_url and config.api_key),
        "source": config.source,
        "base_url": config.base_url,
        "synced_at": config.synced_at,
    }


@app.post("/api/amazon/market/refresh")
def amazon_market_refresh() -> dict:
    """强制重新拉取 MCP 管理台上的 Amazon 上游配置。"""

    from .services import upstream

    upstream.invalidate("amazon")
    config = upstream.current("amazon", force=True)
    return {
        "configured": bool(config.base_url and config.api_key),
        "source": config.source,
        "base_url": config.base_url,
    }


@app.get("/api/amazon/market/search")
def amazon_market_search(keyword: str = "", limit: int = 5, domain: str = "amazon.com") -> dict:
    from .services.amazon_market import AmazonError, search

    try:
        return search(keyword, limit, domain)
    except AmazonError as exc:
        raise HTTPException(status_code=502, detail=f"amazon_unavailable: {exc}")


@app.get("/api/amazon/market/product/{asin}")
def amazon_market_product(asin: str) -> dict:
    from .services.amazon_market import AmazonError, product

    try:
        return product(asin)
    except AmazonError as exc:
        raise HTTPException(status_code=502, detail=f"amazon_unavailable: {exc}")


@app.get("/api/shopee/categories")
def shopee_categories(site: str = "th", language: str = "zh-CN") -> dict:
    try:
        return shopee_market.list_level1_categories(site, language)
    except ZhixiaError as exc:
        raise _shopee_error(exc)

@app.get("/api/shopee/site-overview")
def shopee_site_overview(site: str = "th", days: int = 7, end_date: str = "") -> dict:
    try:
        return shopee_market.site_overview(site, days, end_date or None)
    except ZhixiaError as exc:
        raise _shopee_error(exc)


@app.get("/api/shopee/category-overview")
def shopee_category_overview(site: str = "th", level: int = 1, date: str = "") -> dict:
    try:
        return shopee_market.category_overview(site, level, date or None)
    except ZhixiaError as exc:
        raise _shopee_error(exc)


@app.get("/api/shopee/category-trend")
def shopee_category_trend(
    site: str = "th",
    category_id: int = 0,
    level: int = 1,
    start_date: str = "",
    end_date: str = "",
    granularity: int = 4,
) -> dict:
    try:
        return shopee_market.category_trend(
            site, category_id, level, start_date or None, end_date or None, granularity
        )
    except ZhixiaError as exc:
        raise _shopee_error(exc)


@app.get("/api/shopee/item-ranking")
def shopee_item_ranking(
    site: str = "th",
    category_id: int = 0,
    level: int = 1,
    date: str = "",
    period: int = 3,
    sort_field: int = 1,
    page_no: int = 1,
    page_size: int = 10,
) -> dict:
    try:
        return shopee_market.item_ranking(
            site, category_id, level, date or None, period, sort_field, page_no, page_size
        )
    except ZhixiaError as exc:
        raise _shopee_error(exc)


@app.get("/api/shopee/word-ranking")
def shopee_word_ranking(
    site: str = "th",
    category_id: int = 0,
    level: int = 1,
    date: str = "",
    period: int = 3,
    sort_field: int = 1,
    page_no: int = 1,
    page_size: int = 10,
) -> dict:
    try:
        return shopee_market.word_ranking(
            site, category_id, level, date or None, period, sort_field, page_no, page_size
        )
    except ZhixiaError as exc:
        raise _shopee_error(exc)


def _probe(url: str, require_ok: bool) -> tuple[bool, str]:
    """探活：拿到响应就算进程在；require_ok 时还要求 2xx/3xx。"""

    try:
        response = httpx.get(url, timeout=2.5, follow_redirects=True)
    except httpx.HTTPError as exc:
        return False, type(exc).__name__
    if require_ok and response.status_code >= 400:
        return False, f"HTTP {response.status_code}"
    return True, f"HTTP {response.status_code}"


@app.get("/api/mcp-platform/status")
def mcp_platform_status() -> dict:
    """MCP 平台 / 管理台可用性：前端打开管理台前先探一次，避免点出空白标签页。"""

    api_ready, api_detail = _probe(settings.mcp_admin_url, require_ok=False)
    console_probe_url = settings.mcp_console_probe_url or settings.mcp_console_url
    console_ready, console_detail = _probe(console_probe_url, require_ok=True)
    checks = [
        {
            "name": "api",
            "label": "MCP 平台 API",
            "url": settings.mcp_admin_url,
            "ready": api_ready,
            "detail": api_detail,
        },
        {
            "name": "console",
            "label": "MCP 管理台",
            "url": settings.mcp_console_url,
            "ready": console_ready,
            "detail": console_detail,
        },
    ]
    ready = api_ready and console_ready
    return {
        "ready": ready,
        "console_url": settings.mcp_console_url,
        "checks": checks,
        "hint": "" if ready else "执行 scripts/dev.ps1 start -Only mcp-platform,mcp-admin 后再试",
    }


@app.get("/api/mcp-platform/tools")
def mcp_platform_tools() -> dict:
    """Agent 视角的 MCP 工具目录，business=true 为 6 个业务工具。"""

    try:
        tools = get_tool_provider().list_tools()
    except McpClientError as exc:
        raise _platform_error(exc)
    return {"count": len(tools), "business_tools": list(BUSINESS_TOOLS), "tools": tools}


@app.get("/api/mcp-platform/tools/search")
def mcp_platform_tool_search(q: str = "", limit: int = 5) -> dict:
    """Tool Discovery：按任务描述检索 TopN 业务工具。"""

    try:
        return get_tool_provider().search_tools(q, _limit(limit, 5, 10))
    except McpClientError as exc:
        raise _platform_error(exc)


@app.post("/api/mcp-platform/tools/{tool_name}/call")
def mcp_platform_tool_call(tool_name: str, payload: McpToolCall) -> dict:
    """通过 MCP 平台调用指定工具，返回解析后的业务数据。"""

    try:
        return get_tool_provider().call(tool_name, payload.arguments)
    except McpClientError as exc:
        raise _platform_error(exc)


@app.get("/api/mcp-platform/demo")
def mcp_platform_demo() -> dict:
    """端到端演示：Python Agent -> MCP 平台 -> Python 业务接口。"""

    demo_calls = [
        ("product_search", {"query": "storage box", "limit": 3}),
        ("competitor_snapshot", {"productId": "prod_box_001"}),
        ("review_sample", {"productId": "prod_box_001", "limit": 3}),
        ("supplier_quote", {"productName": "Foldable Storage Box"}),
        ("platform_rule_search", {"platform": "amazon", "ruleType": "max_length"}),
        (
            "listing_validate",
            {
                "title": "Best Foldable Storage Box 60L",
                "bulletPoints": "Durable 600D Oxford fabric | Folds flat in 3 seconds | 60L large capacity",
                "searchTerms": "storage box",
                "platform": "amazon",
            },
        ),
    ]

    provider = get_tool_provider()
    results: list[dict] = []
    for tool_name, arguments in demo_calls:
        try:
            payload = provider.call(tool_name, arguments)
            results.append({"tool": tool_name, "ok": True, "data": payload["data"]})
        except McpClientError as exc:
            results.append({"tool": tool_name, "ok": False, "error": str(exc)})
    return {
        "passed": all(item["ok"] for item in results),
        "count": len(results),
        "results": results,
    }


@app.get("/api/eval/summary")
def eval_summary() -> dict:
    return build_summary()


@app.get("/api/eval/task/{task_id}")
def eval_task(task_id: str) -> dict:
    """针对单个任务计算可解释的评测指标；评测对象、时间、口径都返回给前端。"""

    task = graph_repo.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    state = get_service().get_state(task_id)
    values = state.get("state", {})
    draft = values.get("listing_draft") or {}
    report = values.get("compliance_report") or {}
    materials = values.get("material_matches") or []
    evidence = graph_repo.get_evidence_for_task(task_id)
    with get_conn() as conn:
        gates = [
            dict(row)
            for row in conn.execute(
                "SELECT gate_code, status, approved_by, approved_at FROM task_gate WHERE task_id = ? ORDER BY gate_code",
                (task_id,),
            ).fetchall()
        ]

    bullets = draft.get("bullet_points") or []
    lint_issues = draft.get("lint_issues") or []
    rule_count = int(report.get("rule_count") or len(report.get("rules") or []))
    rule_versions = report.get("rule_versions") or []
    metrics = {
        "evidence_count": len(evidence),
        "material_matches": len(materials),
        "listing_title_length": len(str(draft.get("title") or "")),
        "listing_bullet_count": len(bullets),
        "listing_lint_issues": len(lint_issues),
        "compliance_status": report.get("status") or "NOT_RUN",
        "compliance_errors": int(report.get("error_count") or 0),
        "compliance_warnings": int(report.get("warning_count") or 0),
        "rule_count": rule_count,
        "hit_rule_count": len(report.get("hit_rule_ids") or []),
        "image_count": int(report.get("image_count") or 0),
        "gate_total": len(gates),
        "gate_approved": sum(1 for gate in gates if gate["status"] == "APPROVED"),
    }
    compliance_status = str(report.get("status") or "NOT_RUN")
    stale = bool(report.get("stale"))
    rule_check = {
        "name": "审核规则",
        "value": f"{rule_count} 条 · v{'/'.join(str(item) for item in rule_versions)}"
        if rule_count
        else "未记录规则快照",
        "status": "pass" if rule_count else "pending",
        "hint": "规则来自 compliance_rule；命中明细可在规则库按任务反查"
        if rule_count
        else "旧报告只存计数，重新审核后会写入规则 ID 与版本",
    }
    compliance_label = {"PASSED": "通过", "WARNING": "有警告", "ERROR": "不通过"}.get(
        compliance_status, "未运行"
    )
    compliance_check = {
        "name": "合规报告",
        "value": f"{compliance_label} · 已过期" if stale else compliance_label,
        "status": "pending"
        if stale
        else {"PASSED": "pass", "WARNING": "warn", "ERROR": "fail"}.get(
            compliance_status, "pending"
        ),
        "hint": "内容已更新，旧报告不再覆盖当前版本，需重新审核"
        if stale
        else "G4 前的合规结论",
    }
    checks = [
        {
            "name": "证据链",
            "value": f"{len(evidence)} 条",
            "status": "pass" if evidence else "pending",
            "hint": "Listing/机会卡的结论应有 evidence_id",
        },
        {
            "name": "Listing 结构",
            "value": f"{len(bullets)} 条五点 / {len(str(draft.get('title') or ''))} 字符标题",
            "status": "pass" if len(bullets) == 5 and draft.get("title") else "pending",
            "hint": "五点必须 5 条，标题非空",
        },
        {
            "name": "Listing Lint",
            "value": f"{len(lint_issues)} 个问题",
            "status": "pass" if draft and not lint_issues else "pending",
            "hint": "禁用词、字符数、规格一致性",
        },
        compliance_check,
        rule_check,
        {
            "name": "人工 Gate",
            "value": f"{metrics['gate_approved']}/{len(gates)} 已通过",
            "status": "pass" if gates and metrics["gate_approved"] == len(gates) else "pending",
            "hint": "G1-G4 需要人工确认",
        },
    ]
    # 通过判定：没有 fail / pending 才算通过；warn（如合规 WARNING）算带警告通过，由 G4 人工放行
    failure_types = sorted(
        {
            FAILURE_TYPES[check["name"]]
            for check in checks
            if check["status"] in ("fail", "pending") and check["name"] in FAILURE_TYPES
        }
    )
    warnings = sorted(
        {
            FAILURE_TYPES[check["name"]]
            for check in checks
            if check["status"] == "warn" and check["name"] in FAILURE_TYPES
        }
    )
    return {
        "scope": {
            "type": "task",
            "id": task_id,
            "name": task.get("product_name") or task_id,
            "status": task.get("status"),
            "product_id": task.get("candidate_id")
            or (values.get("selected_opportunity") or {}).get("product_id")
            or "prod_box_001",
        },
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metrics": metrics,
        "gates": gates,
        "checks": checks,
        "passed": not failure_types,
        "failure_types": failure_types,
        "warnings": warnings,
    }


FAILURE_TYPES = {
    "证据链": "EVIDENCE_MISSING",
    "Listing 结构": "STRUCTURE",
    "Listing Lint": "LINT",
    "合规报告": "COMPLIANCE",
    "审核规则": "RULE_SNAPSHOT",
    "人工 Gate": "GATE_PENDING",
}


@app.get("/api/eval/tasks-overview")
def eval_tasks_overview(limit: int = 20) -> dict:
    """按任务聚合通过率与失败类型分布，只统计已完成任务，避免未跑完的任务拉低通过率。"""

    size = max(1, min(limit, 100))
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, product_name, updated_at FROM listing_task "
            "WHERE status = 'COMPLETED' ORDER BY updated_at DESC LIMIT ?",
            (size,),
        ).fetchall()

    results: list[dict] = []
    failures: dict[str, int] = {}
    warnings: dict[str, int] = {}
    passed_count = 0
    for row in rows:
        try:
            payload = eval_task(row["id"])
        except HTTPException:
            continue
        if payload["passed"]:
            passed_count += 1
        for failure in payload["failure_types"]:
            failures[failure] = failures.get(failure, 0) + 1
        for warning in payload.get("warnings") or []:
            warnings[warning] = warnings.get(warning, 0) + 1
        results.append(
            {
                "task_id": row["id"],
                "product_name": row["product_name"] or "",
                "passed": payload["passed"],
                "failure_types": payload["failure_types"],
                "warnings": payload.get("warnings") or [],
                "checks_not_pass": [
                    {"name": item["name"], "status": item["status"]}
                    for item in payload["checks"]
                    if item["status"] != "pass"
                ],
            }
        )

    total = len(results)
    return {
        "scope": {"type": "tasks", "status": "COMPLETED", "limit": size, "evaluated": total},
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "passed": passed_count,
        "failed": total - passed_count,
        "pass_rate": round(passed_count / total, 4) if total else 0.0,
        "failure_distribution": [
            {"type": key, "count": value}
            for key, value in sorted(failures.items(), key=lambda item: item[1], reverse=True)
        ],
        "warning_distribution": [
            {"type": key, "count": value}
            for key, value in sorted(warnings.items(), key=lambda item: item[1], reverse=True)
        ],
        "tasks": results,
    }


@app.get("/api/eval/history")
def eval_history(limit: int = 20) -> dict:
    """已落库的评测运行记录（eval_result 按 run_id 聚合）。"""

    return {"runs": list_runs(limit)}


@app.get("/api/eval/online")
def eval_online(days: int = 7) -> dict:
    """线上监控：任务侧统计 + MCP 审计指标（P95 / 错误率 / 调用量）。"""

    return build_online_summary(days)


@app.get("/api/eval/bad-cases")
def eval_bad_cases(limit: int = 50) -> dict:
    """人工改写、失败任务、未处理审核问题 → 候选评测样本。"""

    rows = bad_cases(limit)
    return {"count": len(rows), "items": rows}


@app.get("/api/eval/bad-cases/export")
def eval_bad_cases_export(limit: int = 200) -> Response:
    rows = bad_cases(limit)
    return Response(
        content=bad_cases_csv(rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="qingyi_bad_cases.csv"'},
    )


@app.get("/api/ops/review-analysis")
def review_analysis_endpoint(product_id: str = "prod_box_001") -> dict:
    try:
        return review_analysis.analyze(product_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="product_not_found")


@app.get("/api/ops/ad-diagnosis")
def ad_diagnosis_endpoint(product_id: str = "prod_box_001") -> dict:
    try:
        result = ad_diagnosis.analyze(product_id)
        note = agent_profiles.suggest("ops",result)
        if note and isinstance(result,dict): result["model_advice"]=note
        return result
    except KeyError:
        raise HTTPException(status_code=404, detail="ad_snapshot_not_found")


@app.get("/api/agents/intents")
def agent_intents() -> dict:
    return {"intents": list_agent_intents()}


@app.post("/api/agents/route")
def agent_route(payload: AgentRoutePayload) -> dict:
    try:
        return route_agent(payload.intent, payload.platform, payload.inputs)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/skills")
def list_skills() -> dict:
    """从 Skill 注册表返回当前能力与状态。"""

    skills = list_skill_registry()
    return {"skills": skills, "count": len(skills)}

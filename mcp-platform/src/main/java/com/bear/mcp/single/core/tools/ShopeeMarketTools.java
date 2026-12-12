package com.bear.mcp.single.core.tools;

import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.util.Map;

/**
 * Shopee 市场数据工具。
 *
 * <p>数据由 Python Agent 服务对接知虾（zhixia）MCP 后统一提供；
 * 本类只做 MCP 协议适配，让 Agent 通过治理平台发现和调用市场数据能力。</p>
 */
@Component
public class ShopeeMarketTools {

    private final RestClient client;

    public ShopeeMarketTools(
            @Value("${yf.agent.base-url:http://127.0.0.1:8010}") String baseUrl) {
        this.client = RestClient.builder().baseUrl(baseUrl).build();
    }

    @Tool(name = "shopee_category_list",
            description = "查询 Shopee 站点的一级类目及类目 ID。选品、榜单、市场分析都先用它定位 categoryId。")
    public Map<String, Object> categoryList(
            @ToolParam(description = "站点编码：th=泰国、my=马来西亚、id=印尼、tw=台湾、ph=菲律宾、sg=新加坡、vn=越南、br=巴西")
            String site,
            @ToolParam(required = false, description = "类目语言，默认 zh-CN；可选 zh-CN/zh-TW/en-US/th-TH/id-ID/vi-VN/pt-BR")
            String language) {
        String lang = language == null || language.isBlank() ? "zh-CN" : language;
        return get("/api/shopee/categories?site={site}&language={language}", site, lang);
    }

    @Tool(name = "shopee_market_overview",
            description = "查询 Shopee 站点指定账期的一级类目市场大盘：销量、GMV、商品数、店铺数、均价。用于判断类目规模和竞争度。")
    public Map<String, Object> marketOverview(
            @ToolParam(description = "站点编码：th/my/id/tw/ph/sg/vn/br") String site,
            @ToolParam(required = false, description = "账期 yyyy-MM-dd，默认最近可用的 T+1 日期") String date,
            @ToolParam(required = false, description = "类目层级，默认 1（一级类目）") Integer level) {
        return get(
                "/api/shopee/category-overview?site={site}&date={date}&level={level}",
                site,
                date == null ? "" : date,
                level == null ? 1 : level);
    }

    @Tool(name = "shopee_item_ranking",
            description = "查询 Shopee 类目商品榜单：热销榜/飙升榜、天/周/月周期。返回商品名、价格、销量、GMV、评分和店铺。")
    public Map<String, Object> itemRanking(
            @ToolParam(description = "站点编码：th/my/id/tw/ph/sg/vn/br") String site,
            @ToolParam(description = "类目 ID，来自 shopee_category_list 或 shopee_market_overview") int categoryId,
            @ToolParam(required = false, description = "类目层级，默认 1") Integer level,
            @ToolParam(required = false, description = "榜单日期 yyyy-MM-dd，默认最近可用日期") String date,
            @ToolParam(required = false, description = "榜单周期：1=天榜 2=周榜 3=月榜，默认 3") Integer period,
            @ToolParam(required = false, description = "排序：1=热销榜 2=飙升榜，默认 1") Integer sortField,
            @ToolParam(required = false, description = "页码，默认 1") Integer pageNo,
            @ToolParam(required = false, description = "每页条数，默认 10，最大 10") Integer pageSize) {
        return get(
                "/api/shopee/item-ranking?site={site}&category_id={categoryId}&level={level}&date={date}"
                        + "&period={period}&sort_field={sortField}&page_no={pageNo}&page_size={pageSize}",
                site,
                categoryId,
                level == null ? 1 : level,
                date == null ? "" : date,
                period == null ? 3 : period,
                sortField == null ? 1 : sortField,
                pageNo == null ? 1 : pageNo,
                pageSize == null ? 10 : pageSize);
    }

    @Tool(name = "shopee_keyword_ranking",
            description = "查询 Shopee 类目热搜词榜单：搜索指数、销量、GMV、商品数和推荐价格。用于关键词与卖点提炼。")
    public Map<String, Object> keywordRanking(
            @ToolParam(description = "站点编码：th/my/id/tw/ph/sg/vn/br") String site,
            @ToolParam(description = "类目 ID，来自 shopee_category_list 或 shopee_market_overview") int categoryId,
            @ToolParam(required = false, description = "类目层级，默认 1") Integer level,
            @ToolParam(required = false, description = "榜单日期 yyyy-MM-dd，默认最近可用日期") String date,
            @ToolParam(required = false, description = "榜单周期：1=天榜 2=周榜 3=月榜，默认 3") Integer period,
            @ToolParam(required = false, description = "排序：1=热销榜 2=飙升榜，默认 1") Integer sortField,
            @ToolParam(required = false, description = "页码，默认 1") Integer pageNo,
            @ToolParam(required = false, description = "每页条数，默认 10，最大 10") Integer pageSize) {
        return get(
                "/api/shopee/word-ranking?site={site}&category_id={categoryId}&level={level}&date={date}"
                        + "&period={period}&sort_field={sortField}&page_no={pageNo}&page_size={pageSize}",
                site,
                categoryId,
                level == null ? 1 : level,
                date == null ? "" : date,
                period == null ? 3 : period,
                sortField == null ? 1 : sortField,
                pageNo == null ? 1 : pageNo,
                pageSize == null ? 10 : pageSize);
    }

    private Map<String, Object> get(String uri, Object... variables) {
        try {
            return client.get().uri(uri, variables).retrieve().body(Map.class);
        } catch (Exception exception) {
            return Map.of(
                    "error", exception.getClass().getSimpleName(),
                    "message", String.valueOf(exception.getMessage()));
        }
    }
}

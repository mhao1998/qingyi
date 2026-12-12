package com.bear.mcp.single.core.tools;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * 工具结果截断：工具返回会直接进入 Agent 上下文，过长的结果既贵又会挤掉有效信息。
 *
 * <p>对纯文本保留头尾并标注原始长度；对 JSON-RPC 响应只截断 {@code result.content[].text}
 * 与 {@code error.message}，避免破坏协议结构。</p>
 */
@Component
public class ToolResultLimiter {

    public static final int DEFAULT_MAX_CHARS = 8000;
    private static final double HEAD_RATIO = 0.7;
    private static final int MARKER_RESERVE = 64;

    private final int maxChars;
    private final ObjectMapper objectMapper = new ObjectMapper();

    public ToolResultLimiter(@Value("${bear.tool.result-max-chars:" + DEFAULT_MAX_CHARS + "}") int maxChars) {
        this.maxChars = maxChars > 0 ? maxChars : DEFAULT_MAX_CHARS;
    }

    public int maxChars() {
        return maxChars;
    }

    /** 超长文本保留前 70% 与尾部，并在中间标注原始长度。 */
    public String limit(String text) {
        if (text == null || text.length() <= maxChars) {
            return text;
        }
        int head = (int) Math.ceil(maxChars * HEAD_RATIO);
        int tail = Math.max(0, maxChars - head - MARKER_RESERVE);
        String marker = "\n…[结果已截断：原始 " + text.length() + " 字符，仅保留首尾]…\n";
        return text.substring(0, head) + marker + text.substring(text.length() - tail);
    }

    /** 截断 JSON-RPC 响应里的文本内容；解析失败时原样返回，避免写出坏 JSON。 */
    public String limitJsonRpc(String body) {
        if (body == null || body.isBlank() || body.length() <= maxChars) {
            return body;
        }
        try {
            JsonNode root = objectMapper.readTree(body);
            boolean changed = false;
            JsonNode content = root.path("result").path("content");
            if (content.isArray()) {
                for (JsonNode item : content) {
                    if (!item.isObject() || !item.has("text")) {
                        continue;
                    }
                    String original = item.path("text").asText("");
                    String limited = limit(original);
                    if (!limited.equals(original)) {
                        ((ObjectNode) item).put("text", limited);
                        changed = true;
                    }
                }
            }
            JsonNode error = root.path("error");
            if (error.isObject() && error.has("message")) {
                String original = error.path("message").asText("");
                String limited = limit(original);
                if (!limited.equals(original)) {
                    ((ObjectNode) error).put("message", limited);
                    changed = true;
                }
            }
            return changed ? objectMapper.writeValueAsString(root) : body;
        } catch (Exception ignored) {
            return body;
        }
    }
}

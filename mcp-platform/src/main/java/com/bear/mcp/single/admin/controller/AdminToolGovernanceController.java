package com.bear.mcp.single.admin.controller;

import com.bear.mcp.single.common.api.ApiResponse;
import com.bear.mcp.single.core.entity.McpToolGovernanceFindingEntity;
import com.bear.mcp.single.core.governance.ToolGovernanceService;
import com.bear.mcp.single.core.mapper.McpToolGovernanceFindingMapper;
import org.springframework.web.bind.annotation.CrossOrigin;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 管理端 Tool 治理：查看建议、手动触发扫描、人工忽略。
 *
 * <p>治理只产出建议，合并或下线仍由人工决定。</p>
 */
@RestController
@CrossOrigin
@RequestMapping("/api/admin/tool-governance")
public class AdminToolGovernanceController {

    private final ToolGovernanceService governanceService;
    private final McpToolGovernanceFindingMapper findingMapper;

    public AdminToolGovernanceController(ToolGovernanceService governanceService,
                                         McpToolGovernanceFindingMapper findingMapper) {
        this.governanceService = governanceService;
        this.findingMapper = findingMapper;
    }

    /** 建议列表，可按状态过滤（PENDING / IGNORED / MERGE_PLANNED）。 */
    @GetMapping("/findings")
    public ApiResponse<List<McpToolGovernanceFindingEntity>> findings(
            @RequestParam(name = "status", required = false) String status) {
        return ApiResponse.success(findingMapper.findAll(status));
    }

    /** 工具快照与待处理数量，页面顶部用。 */
    @GetMapping("/summary")
    public ApiResponse<Map<String, Object>> summary() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("tools", governanceService.snapshot());
        data.put("pending", findingMapper.countByStatus("PENDING"));
        data.put("ignored", findingMapper.countByStatus("IGNORED"));
        data.put("enabled", governanceService.isEnabled());
        return ApiResponse.success(data);
    }

    /** 手动触发一轮扫描（定时 Job 之外的手动入口）。 */
    @PostMapping("/scan")
    public ApiResponse<Map<String, Object>> scan() {
        return ApiResponse.success(governanceService.scan("manual"));
    }

    /** 人工忽略某条建议，后续扫描不会再覆盖。 */
    @PostMapping("/findings/{id}/ignore")
    public ApiResponse<Map<String, Object>> ignore(@PathVariable("id") Long id) {
        int updated = findingMapper.updateStatus(id, "IGNORED");
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("id", id);
        data.put("updated", updated);
        data.put("status", "IGNORED");
        return ApiResponse.success(data);
    }
}

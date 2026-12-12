package com.bear.mcp.single.admin.controller;

import com.bear.mcp.single.admin.req.AdminUpstreamApiSaveReq;
import com.bear.mcp.single.admin.res.AdminUpstreamApiRes;
import com.bear.mcp.single.admin.service.AdminUpstreamApiService;
import com.bear.mcp.single.common.api.ApiResponse;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

/** 上游 API 管理入口：换地址、换 Key、测连通。 */
@RestController
@CrossOrigin
@RequestMapping("/api/admin/upstream-apis")
public class AdminUpstreamApiController {
    private final AdminUpstreamApiService service;

    public AdminUpstreamApiController(AdminUpstreamApiService service) {
        this.service = service;
    }

    @GetMapping
    public ApiResponse<List<AdminUpstreamApiRes>> list() {
        return ApiResponse.success(service.list());
    }

    @PostMapping
    public ApiResponse<AdminUpstreamApiRes> create(
            @Valid @RequestBody AdminUpstreamApiSaveReq req,
            @RequestAttribute(value = "adminUserId", required = false) Long adminUserId) {
        return ApiResponse.success(service.create(req, adminUserId));
    }

    @PutMapping("/{id}")
    public ApiResponse<AdminUpstreamApiRes> update(
            @PathVariable Long id,
            @Valid @RequestBody AdminUpstreamApiSaveReq req,
            @RequestAttribute(value = "adminUserId", required = false) Long adminUserId) {
        return ApiResponse.success(service.update(id, req, adminUserId));
    }

    @PostMapping("/{id}/test")
    public ApiResponse<Void> test(@PathVariable Long id) {
        service.test(id);
        return ApiResponse.success();
    }

    @PostMapping("/test")
    public ApiResponse<Void> testDraft(@Valid @RequestBody AdminUpstreamApiSaveReq req) {
        service.test(req);
        return ApiResponse.success();
    }

    @GetMapping("/{id}/history")
    public ApiResponse<List<Map<String, Object>>> history(@PathVariable Long id) {
        return ApiResponse.success(service.history(id));
    }

    @PostMapping("/{id}/rollback/{versionId}")
    public ApiResponse<AdminUpstreamApiRes> rollback(
            @PathVariable Long id,
            @PathVariable Long versionId,
            @RequestAttribute(value = "adminUserId", required = false) Long adminUserId) {
        return ApiResponse.success(service.rollback(id, versionId, adminUserId));
    }
}

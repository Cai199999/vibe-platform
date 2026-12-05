package com.vibeplatform.bff.archive;

import com.vibeplatform.bff.admin.IsAdmin;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * 归档数据查询与保留策略治理。
 *
 * <p>Run / 审批 / 指标已从内存落到 MySQL，管理台与巡检脚本从这里读取
 * 重启后仍可用的历史口径。</p>
 */
@RestController
@RequestMapping("/api/v1/admin/archive")
@IsAdmin
public class AdminArchiveController {

    private final RunArchiveService archiveService;
    private final RetentionService retentionService;

    public AdminArchiveController(
            RunArchiveService archiveService,
            RetentionService retentionService
    ) {
        this.archiveService = archiveService;
        this.retentionService = retentionService;
    }

    @GetMapping("/runs")
    public Map<String, Object> runs(
            @RequestParam(defaultValue = "50") int limit,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(Map.of(
                "limit", Math.max(1, Math.min(limit, 500)),
                "items", archiveService.listRuns(limit)
        ), requestId);
    }

    @GetMapping("/approvals")
    public Map<String, Object> approvals(
            @RequestParam(defaultValue = "50") int limit,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(Map.of(
                "limit", Math.max(1, Math.min(limit, 500)),
                "items", archiveService.listApprovals(limit)
        ), requestId);
    }

    @GetMapping("/summary")
    public Map<String, Object> summary(
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(archiveService.summary(), requestId);
    }

    @GetMapping("/retention")
    public Map<String, Object> retention(
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(retentionService.policy(), requestId);
    }

    @PostMapping("/retention/purge")
    public Map<String, Object> purge(
            @RequestHeader(name = "X-Request-Id", required = false) String requestId
    ) {
        return wrap(retentionService.purgeExpired(), requestId);
    }

    private Map<String, Object> wrap(Object data, String requestId) {
        String effectiveRequestId =
                requestId == null || requestId.isBlank()
                        ? UUID.randomUUID().toString()
                        : requestId;
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("data", data);
        response.put("requestId", effectiveRequestId);
        return response;
    }
}

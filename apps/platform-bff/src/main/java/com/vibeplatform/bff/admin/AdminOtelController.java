package com.vibeplatform.bff.admin;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** 管理端：生成应用运行态指标（来自本地 OTel Collector）。 */
@RestController
@RequestMapping("/api/v1/admin/otel")
@IsAdmin
public class AdminOtelController {

    private final OtelAppMetricsService metricsService;

    public AdminOtelController(OtelAppMetricsService metricsService) {
        this.metricsService = metricsService;
    }

    @GetMapping("/apps")
    public Map<String, Object> apps() {
        return metricsService.summary();
    }
}

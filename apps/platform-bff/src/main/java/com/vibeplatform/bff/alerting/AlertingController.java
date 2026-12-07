package com.vibeplatform.bff.alerting;

import com.vibeplatform.bff.admin.AdminMetricsDtos.Overview;
import com.vibeplatform.bff.admin.IsAdmin;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * 告警台账与演练 API。
 *
 * <p>日常只读最近告警；{@code /evaluate} 用真实指标立即巡检；
 * {@code /drill} 注入合成指标或熔断场景，跳过冷却，用于值班演练与
 * 端到端验证。所有入口都由 {@link IsAdmin} 保护。</p>
 */
@RestController
@RequestMapping("/api/v1/admin/alerts")
@IsAdmin
public class AlertingController {

    public record DrillRequest(
            String scenario,
            Double successRate,
            Long sampleSize,
            String traceId,
            String channel
    ) {
    }

    private final AlertingService alertingService;

    public AlertingController(AlertingService alertingService) {
        this.alertingService = alertingService;
    }

    @GetMapping
    public Map<String, Object> recent(
            @RequestParam(name = "limit", defaultValue = "20") int limit
    ) {
        List<AlertingService.Alert> items = alertingService.recent(limit);
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("settings", alertingService.settings());
        data.put("total", items.size());
        data.put("items", items);
        return data;
    }

    /** Webhook 投递结果：PENDING / DELIVERED / FAILED，含尝试次数与错误。 */
    @GetMapping("/deliveries")
    public Map<String, Object> deliveries(
            @RequestParam(name = "limit", defaultValue = "20") int limit
    ) {
        List<AlertingService.DeliveryStatus> items = alertingService.deliveries(limit);
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("total", items.size());
        data.put("items", items);
        return data;
    }

    @PostMapping("/evaluate")
    public Map<String, Object> evaluate() {
        return result(alertingService.evaluate());
    }

    @PostMapping("/drill")
    public Map<String, Object> drill(@RequestBody(required = false) DrillRequest request) {
        DrillRequest effective = request == null
                ? new DrillRequest(null, null, null, null, null)
                : request;
        String scenario = effective.scenario() == null
                ? "error_rate"
                : effective.scenario().trim().toLowerCase();
        if ("circuit_open".equals(scenario) || "circuit".equals(scenario)) {
            String channel = effective.channel() == null || effective.channel().isBlank()
                    ? "run"
                    : effective.channel();
            AlertingService.Alert alert =
                    alertingService.drillCircuitOpen(channel, effective.traceId());
            return result(alert == null ? List.of() : List.of(alert));
        }
        double successRate = effective.successRate() == null
                ? 0.4
                : effective.successRate();
        long sampleSize = effective.sampleSize() == null ? 10 : effective.sampleSize();
        Overview overview = new Overview(
                0,
                sampleSize,
                sampleSize,
                successRate,
                sampleSize,
                0
        );
        return result(alertingService.drillEvaluate(overview, effective.traceId()));
    }

    private Map<String, Object> result(List<AlertingService.Alert> alerts) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("settings", alertingService.settings());
        data.put("count", alerts.size());
        data.put("alerts", alerts);
        return data;
    }
}

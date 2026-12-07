package com.vibeplatform.bff.admin;

import static org.assertj.core.api.Assertions.assertThat;

import com.vibeplatform.bff.alerting.AlertingProperties;
import com.vibeplatform.bff.alerting.AlertingService;
import com.vibeplatform.bff.run.RunSandboxRegistry;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class OtelAppAlertServiceTest {

    @TempDir
    Path tempDir;

    private AlertingService alerting() {
        AlertingProperties properties = new AlertingProperties(
                true,
                "",
                0.5,
                5,
                60_000L,
                60_000L,
                tempDir.resolve("alerts.jsonl").toString(),
                1_000,
                "",
                3,
                50L
        );
        return new AlertingService(
                properties,
                new AdminMetricsService(new RunSandboxRegistry())
        );
    }

    @Test
    void highAppErrorRateEmitsAlertWithTraceId() {
        OtelAppMetricsService metrics = new OtelAppMetricsService(
                "http://127.0.0.1:1"
        ) {
            @Override
            public Map<String, Object> summary() {
                return Map.of(
                        "apps",
                        Map.of(
                                "tenant_a|proj_1",
                                Map.of(
                                        "appId", "proj_1",
                                        "tenantId", "tenant_a",
                                        "spans", 10,
                                        "errors", 3,
                                        "lastTraceId", "trc_app",
                                        "lastSpanName", "ai.chat"
                                )
                        )
                );
            }
        };
        AlertingService alerting = alerting();
        OtelAppAlertService service = new OtelAppAlertService(
                metrics,
                alerting,
                true,
                0.2,
                5
        );

        int emitted = service.evaluate();

        assertThat(emitted).isEqualTo(1);
        List<AlertingService.Alert> alerts = alerting.recent(10);
        assertThat(alerts).hasSize(1);
        AlertingService.Alert alert = alerts.get(0);
        assertThat(alert.code()).isEqualTo("APP_ERROR_RATE_HIGH:proj_1");
        assertThat(alert.traceId()).isEqualTo("trc_app");
        assertThat(alert.metrics())
                .containsEntry("appId", "proj_1")
                .containsEntry("tenantId", "tenant_a");
        assertThat(alert.suggestion()).contains("traceId");
    }

    @Test
    void lowSampleOrHealthyAppsStaySilent() {
        OtelAppMetricsService metrics = new OtelAppMetricsService(
                "http://127.0.0.1:1"
        ) {
            @Override
            public Map<String, Object> summary() {
                return Map.of(
                        "apps",
                        Map.of(
                                "a", Map.of("appId", "a", "spans", 2, "errors", 2),
                                "b", Map.of("appId", "b", "spans", 10, "errors", 0)
                        )
                );
            }
        };
        OtelAppAlertService service = new OtelAppAlertService(
                metrics,
                alerting(),
                true,
                0.2,
                5
        );

        assertThat(service.evaluate()).isZero();
    }
}

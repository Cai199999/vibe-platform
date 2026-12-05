package com.vibeplatform.bff.alerting;

import static org.assertj.core.api.Assertions.assertThat;

import com.sun.net.httpserver.HttpServer;
import com.vibeplatform.bff.admin.AdminMetricsDtos.Overview;
import com.vibeplatform.bff.admin.AdminMetricsService;
import com.vibeplatform.bff.run.RunSandboxRegistry;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class AlertingServiceTest {

    @TempDir
    Path tempDir;

    private AlertingService service(String webhookUrl) {
        AlertingProperties properties = new AlertingProperties(
                true,
                webhookUrl,
                0.5,
                5,
                60_000L,
                60_000L,
                tempDir.resolve("alerts.jsonl").toString(),
                1_000
        );
        return new AlertingService(
                properties,
                new AdminMetricsService(new RunSandboxRegistry())
        );
    }

    private static Overview overview(double successRate, long sampleSize) {
        return new Overview(0, sampleSize, sampleSize, successRate, sampleSize, 0);
    }

    @Test
    void errorRateAboveThresholdEmitsAlertWithTraceIdAndSuggestion() throws IOException {
        AlertingService service = service("");

        List<AlertingService.Alert> alerts = service.evaluate(
                overview(0.4, 10),
                "trc_error_rate"
        );

        assertThat(alerts).hasSize(1);
        AlertingService.Alert alert = alerts.get(0);
        assertThat(alert.code()).isEqualTo(AlertingService.ERROR_RATE_HIGH);
        assertThat(alert.traceId()).isEqualTo("trc_error_rate");
        assertThat(alert.suggestion()).contains("traceId");
        assertThat(alert.metrics())
                .containsEntry("sampleSize", 10L)
                .containsEntry("errorRate", 0.6);

        List<String> lines = Files.readAllLines(tempDir.resolve("alerts.jsonl"));
        assertThat(lines).hasSize(1);
        assertThat(lines.get(0)).contains("RUN_ERROR_RATE_HIGH");
        assertThat(service.recent(10)).hasSize(1);
    }

    @Test
    void belowThresholdOrTooFewSamplesStaysSilent() {
        AlertingService service = service("");

        assertThat(service.evaluate(overview(0.8, 10), "trc_ok")).isEmpty();
        assertThat(service.evaluate(overview(0.0, 3), "trc_small")).isEmpty();
        assertThat(service.recent(10)).isEmpty();
    }

    @Test
    void cooldownSuppressesDuplicatesButDrillForces() {
        AlertingService service = service("");

        assertThat(service.evaluate(overview(0.4, 10), "trc_one")).hasSize(1);
        assertThat(service.evaluate(overview(0.4, 10), "trc_two")).isEmpty();
        assertThat(service.drillEvaluate(overview(0.4, 10), "trc_drill")).hasSize(1);
        assertThat(service.recent(10)).hasSize(2);
    }

    @Test
    void circuitOpenAlertIsCriticalAndCanDrillThroughCooldown() {
        AlertingService service = service("");

        assertThat(service.notifyCircuitOpen("run", "trc_open")).isNotNull();
        assertThat(service.notifyCircuitOpen("run", "trc_open_again")).isNull();
        AlertingService.Alert drill = service.drillCircuitOpen("interactive", "trc_drill");

        assertThat(drill.code()).isEqualTo(AlertingService.CIRCUIT_OPEN);
        assertThat(drill.severity()).isEqualTo("CRITICAL");
        assertThat(drill.traceId()).isEqualTo("trc_drill");
        assertThat(drill.metrics()).containsEntry("channel", "interactive");
        assertThat(drill.suggestion()).contains("python-ai");
    }

    @Test
    void webhookReceivesAlertJson() throws IOException {
        AtomicReference<String> body = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/hook", exchange -> {
            body.set(new String(
                    exchange.getRequestBody().readAllBytes(),
                    StandardCharsets.UTF_8
            ));
            exchange.sendResponseHeaders(200, -1);
            exchange.close();
        });
        server.start();
        try {
            String url = "http://127.0.0.1:" + server.getAddress().getPort() + "/hook";
            AlertingService service = service(url);

            service.evaluate(overview(0.2, 20), "trc_webhook");

            assertThat(body.get())
                    .contains("RUN_ERROR_RATE_HIGH")
                    .contains("trc_webhook")
                    .contains("suggestion");
        } finally {
            server.stop(0);
        }
    }
}

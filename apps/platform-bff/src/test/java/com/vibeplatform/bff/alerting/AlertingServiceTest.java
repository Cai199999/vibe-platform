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
import java.util.HexFormat;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class AlertingServiceTest {

    @TempDir
    Path tempDir;

    private AlertingService service(String webhookUrl) {
        return service(webhookUrl, "", 3, 50L);
    }

    private AlertingService service(
            String webhookUrl,
            String secret,
            int maxAttempts,
            long backoffMs
    ) {
        AlertingProperties properties = new AlertingProperties(
                true,
                webhookUrl,
                0.5,
                5,
                60_000L,
                60_000L,
                tempDir.resolve("alerts.jsonl").toString(),
                1_000,
                secret,
                maxAttempts,
                backoffMs
        );
        return new AlertingService(
                properties,
                new AdminMetricsService(new RunSandboxRegistry())
        );
    }

    private static AlertingService.DeliveryStatus awaitDelivery(
            AlertingService service,
            String alertId,
            String expectedStatus
    ) throws InterruptedException {
        long deadline = System.currentTimeMillis() + 5_000;
        while (System.currentTimeMillis() < deadline) {
            for (AlertingService.DeliveryStatus status : service.deliveries(50)) {
                if (status.alertId().equals(alertId)
                        && status.status().equals(expectedStatus)) {
                    return status;
                }
            }
            Thread.sleep(20);
        }
        return null;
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
    void webhookReceivesAlertJsonWithSignedHeaders() throws Exception {
        AtomicReference<String> body = new AtomicReference<>();
        AtomicReference<String> signature = new AtomicReference<>();
        AtomicReference<String> traceHeader = new AtomicReference<>();
        AtomicReference<String> alertHeader = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/hook", exchange -> {
            body.set(new String(
                    exchange.getRequestBody().readAllBytes(),
                    StandardCharsets.UTF_8
            ));
            signature.set(exchange.getRequestHeaders().getFirst("X-Vibe-Signature"));
            traceHeader.set(exchange.getRequestHeaders().getFirst("X-Vibe-Trace-Id"));
            alertHeader.set(exchange.getRequestHeaders().getFirst("X-Vibe-Alert-Id"));
            exchange.sendResponseHeaders(200, -1);
            exchange.close();
        });
        server.start();
        AlertingService service = null;
        try {
            String url = "http://127.0.0.1:" + server.getAddress().getPort() + "/hook";
            service = service(url, "s3cret", 3, 20L);

            List<AlertingService.Alert> alerts =
                    service.evaluate(overview(0.2, 20), "trc_webhook");
            AlertingService.DeliveryStatus delivery =
                    awaitDelivery(service, alerts.get(0).id(), "DELIVERED");

            assertThat(delivery).isNotNull();
            assertThat(delivery.attempts()).isEqualTo(1);
            assertThat(body.get())
                    .contains("RUN_ERROR_RATE_HIGH")
                    .contains("trc_webhook")
                    .contains("suggestion");
            assertThat(traceHeader.get()).isEqualTo("trc_webhook");
            assertThat(alertHeader.get()).isEqualTo(alerts.get(0).id());
            assertThat(signature.get()).isEqualTo(hmacSha256(body.get(), "s3cret"));
        } finally {
            if (service != null) {
                service.shutdown();
            }
            server.stop(0);
        }
    }

    @Test
    void webhookRetriesServerErrorsThenDelivers() throws Exception {
        AtomicInteger hits = new AtomicInteger();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/hook", exchange -> {
            int attempt = hits.incrementAndGet();
            exchange.getRequestBody().readAllBytes();
            exchange.sendResponseHeaders(attempt < 3 ? 500 : 200, -1);
            exchange.close();
        });
        server.start();
        AlertingService service = null;
        try {
            String url = "http://127.0.0.1:" + server.getAddress().getPort() + "/hook";
            service = service(url, "", 3, 10L);

            List<AlertingService.Alert> alerts =
                    service.evaluate(overview(0.2, 20), "trc_retry");
            AlertingService.DeliveryStatus delivery =
                    awaitDelivery(service, alerts.get(0).id(), "DELIVERED");

            assertThat(delivery).isNotNull();
            assertThat(delivery.attempts()).isEqualTo(3);
            assertThat(hits.get()).isEqualTo(3);
        } finally {
            if (service != null) {
                service.shutdown();
            }
            server.stop(0);
        }
    }

    @Test
    void webhookDoesNotRetryClientErrors() throws Exception {
        AtomicInteger hits = new AtomicInteger();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/hook", exchange -> {
            hits.incrementAndGet();
            exchange.getRequestBody().readAllBytes();
            exchange.sendResponseHeaders(400, -1);
            exchange.close();
        });
        server.start();
        AlertingService service = null;
        try {
            String url = "http://127.0.0.1:" + server.getAddress().getPort() + "/hook";
            service = service(url, "", 3, 10L);

            List<AlertingService.Alert> alerts =
                    service.evaluate(overview(0.2, 20), "trc_4xx");
            AlertingService.DeliveryStatus delivery =
                    awaitDelivery(service, alerts.get(0).id(), "FAILED");

            assertThat(delivery).isNotNull();
            assertThat(delivery.attempts()).isEqualTo(1);
            assertThat(delivery.statusCode()).isEqualTo(400);
            assertThat(hits.get()).isEqualTo(1);
        } finally {
            if (service != null) {
                service.shutdown();
            }
            server.stop(0);
        }
    }

    private static String hmacSha256(String payload, String secret) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(
                secret.getBytes(StandardCharsets.UTF_8),
                "HmacSHA256"
        ));
        return "sha256=" + HexFormat.of().formatHex(
                mac.doFinal(payload.getBytes(StandardCharsets.UTF_8))
        );
    }
}

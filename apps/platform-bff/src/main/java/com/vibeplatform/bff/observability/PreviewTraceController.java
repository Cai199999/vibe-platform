package com.vibeplatform.bff.observability;

import io.micrometer.tracing.Span;
import io.micrometer.tracing.Tracer;
import java.security.SecureRandom;
import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 预览入口 trace：为一次“打开沙盒预览”生成 W3C traceparent。
 *
 * <p>前端把 traceparent 附加到 iframe URL；生成应用的 AI 面板以它为父
 * 上下文，使“平台打开预览 → 应用 AI 调用 → 工具调用”落在同一 trace。</p>
 *
 * <p>当前请求本身会由 Micrometer 生成 server span；这里再显式建一个
 * preview.open span 以拿到稳定的 traceId / spanId。Tracing 关闭或
 * no-op tracer 返回全 0 时，回退为随机 ID，保证格式合法。</p>
 */
@RestController
@RequestMapping("/api/v1/otel")
public class PreviewTraceController {

    private static final SecureRandom RANDOM = new SecureRandom();

    private final Tracer tracer;

    public PreviewTraceController(Tracer tracer) {
        this.tracer = tracer;
    }

    @GetMapping("/preview-trace")
    public Map<String, Object> previewTrace() {
        Span span = tracer.nextSpan().name("preview.open").start();
        String traceId;
        String spanId;
        try {
            traceId = span.context().traceId();
            spanId = span.context().spanId();
            span.tag("preview.entry", "true");
        } finally {
            span.end();
        }
        if (!validHex(traceId, 32)) {
            traceId = randomHex(32);
        }
        if (!validHex(spanId, 16)) {
            spanId = randomHex(16);
        }
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("traceparent", "00-" + traceId + "-" + spanId + "-01");
        data.put("traceId", traceId);
        return data;
    }

    private static boolean validHex(String value, int length) {
        return value != null
                && value.length() == length
                && value.matches("[0-9a-f]+")
                && !value.matches("0+");
    }

    private static String randomHex(int length) {
        byte[] bytes = new byte[length / 2];
        RANDOM.nextBytes(bytes);
        StringBuilder builder = new StringBuilder(length);
        for (byte item : bytes) {
            builder.append(String.format("%02x", item));
        }
        return builder.toString();
    }
}

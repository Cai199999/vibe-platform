"""生成模板硬化：必填校验、查询过滤与错误信封。"""

from __future__ import annotations

import unittest

from ai_core.fullstack.coders import (
    _AI_BACKEND_MIDDLEWARE,
    _AI_BACKEND_ROUTES,
    _AI_OTEL_MODULE,
)
from ai_core.fullstack.templates import (
    EXPRESS_SERVER_TEMPLATE,
    GENERATED_API_TEST_TEMPLATE,
    SEQUELIZE_DB_TEMPLATE,
)


class GeneratedBackendTemplateTest(unittest.TestCase):
    def test_user_create_requires_explicit_fields(self) -> None:
        self.assertIn("function assertRequired", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("VALIDATION_REQUIRED_FIELDS", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("assertRequired(TABLE, values)", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("assertRequired(def.table, values)", SEQUELIZE_DB_TEMPLATE)
        # 只有种子数据允许补样例默认值。
        self.assertIn(
            "buildValues(row, { allowDefaults: true })", SEQUELIZE_DB_TEMPLATE
        )
        self.assertIn("if (allowDefaults)", SEQUELIZE_DB_TEMPLATE)
        # 审计时间列由服务端自动补，不计入用户必填字段。
        self.assertIn("const AUTO_COLUMNS = new Set([", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("values.created_at = nowIso", SEQUELIZE_DB_TEMPLATE)

    def test_list_filters_are_whitelisted_and_applied(self) -> None:
        self.assertIn("function normalizeFilters", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("function sqliteFilterClause", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("async function ormFilterWhere", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("filters = {}", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("filters: request.query", EXPRESS_SERVER_TEMPLATE)
        self.assertIn("sqliteFilterClause(TABLE, active)", SEQUELIZE_DB_TEMPLATE)

    def test_generated_project_ships_api_tests(self) -> None:
        self.assertIn("node:test", GENERATED_API_TEST_TEMPLATE)
        self.assertIn("missing required fields return 422", GENERATED_API_TEST_TEMPLATE)
        self.assertIn("core CRUD round trip", GENERATED_API_TEST_TEMPLATE)
        self.assertIn("server/api-routes.json", GENERATED_API_TEST_TEMPLATE)
        self.assertIn("DATA_DIR", GENERATED_API_TEST_TEMPLATE)

    def test_ai_client_supports_openai_compatible_base_url(self) -> None:
        self.assertIn("OPENAI_BASE_URL", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("baseURL", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("AI_NOT_CONFIGURED", _AI_BACKEND_MIDDLEWARE)

    def test_ai_chat_has_timeout_retry_budget_and_usage(self) -> None:
        self.assertIn("OPENAI_TIMEOUT_MS", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("timeout: AI_TIMEOUT_MS", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("isRetryableAIError", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("attempt <= 3", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("max_tokens: AI_MAX_TOKENS", _AI_BACKEND_ROUTES)
        self.assertIn("AI_CONTEXT_MAX_CHARS", _AI_BACKEND_ROUTES)
        self.assertIn("usage: completion.usage", _AI_BACKEND_ROUTES)
        self.assertIn("latencyMs", _AI_BACKEND_ROUTES)
        self.assertIn("OPENAI_SYSTEM_PROMPT", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("/api/v1/ai/chat/stream", _AI_BACKEND_ROUTES)
        self.assertIn("/api/v1/ai/agent", _AI_BACKEND_ROUTES)
        self.assertIn("text/event-stream", _AI_BACKEND_ROUTES)
        self.assertIn("search_conversations", _AI_BACKEND_ROUTES)
        self.assertIn("get_current_time", _AI_BACKEND_ROUTES)
        self.assertIn("toolCalls", _AI_BACKEND_ROUTES)
        self.assertIn("/api/v1/ai/agent/stream", _AI_BACKEND_ROUTES)
        self.assertIn("tool_choice", _AI_BACKEND_ROUTES)
        self.assertIn("persistAiTurn", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("/api/v1/ai/history", _AI_BACKEND_ROUTES)
        self.assertIn("/api/v1/ai/metrics", _AI_BACKEND_ROUTES)
        self.assertIn("X-Trace-Id", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("event: 'ai.request'", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("AI_METRICS", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("被压缩的更早对话摘要", _AI_BACKEND_ROUTES)
        self.assertIn("search_knowledge", _AI_BACKEND_ROUTES)
        self.assertIn("KNOWLEDGE_DIR", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("lowStock", SEQUELIZE_DB_TEMPLATE)
        self.assertIn('"stock" <= "threshold"', SEQUELIZE_DB_TEMPLATE)
        self.assertIn("NodeTracerProvider", _AI_OTEL_MODULE)
        self.assertIn("BatchSpanProcessor", _AI_OTEL_MODULE)
        self.assertIn("new Resource", _AI_OTEL_MODULE)
        self.assertIn("OTLPTraceExporter", _AI_OTEL_MODULE)
        self.assertIn("exporter-trace-otlp-proto", _AI_OTEL_MODULE)
        self.assertIn("startAiSpan", _AI_OTEL_MODULE)
        self.assertIn("propagation.extract", _AI_OTEL_MODULE)
        self.assertIn("tenant.id", _AI_OTEL_MODULE)
        self.assertIn("VIBE_TENANT_ID", _AI_OTEL_MODULE)
        self.assertIn("app.id", _AI_OTEL_MODULE)
        self.assertIn("setupOtel()", _AI_BACKEND_MIDDLEWARE)
        self.assertIn("startAiSpan('ai.chat'", _AI_BACKEND_ROUTES)
        self.assertIn("startAiSpan('ai.chat.stream'", _AI_BACKEND_ROUTES)
        self.assertIn("startAiSpan('ai.agent'", _AI_BACKEND_ROUTES)
        self.assertIn("childSpan(agentSpan, `ai.tool.", _AI_BACKEND_ROUTES)

    def test_validation_error_returns_422_envelope(self) -> None:
        self.assertIn("error.status = 422", SEQUELIZE_DB_TEMPLATE)
        self.assertIn("const status = error.status || 500", EXPRESS_SERVER_TEMPLATE)
        self.assertIn("code: error.code || 'INTERNAL_ERROR'", EXPRESS_SERVER_TEMPLATE)
        self.assertIn("...(error.fields", EXPRESS_SERVER_TEMPLATE)


if __name__ == "__main__":
    unittest.main()

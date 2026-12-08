# 2026-12-08 · 默认 flash，用户要求时切 v4

## 配置

- `.env` / `.env.example` / `docker-compose.yml` 默认值统一改为：
  - `DEEPSEEK_MODEL=deepseek-flash`
  - `MODEL_FAST_NAME=deepseek-flash`
  - `MODEL_STRONG_NAME=deepseek-flash`
- 新增：
  - `MODEL_V4_NAME=deepseek-v4-pro`
  - `MODEL_OVERRIDE_TTL_SECONDS=7200`

## 运行期切换（不重启）

- 新增 `ai_core/adapters/model/override.py`：进程级覆盖，带 TTL。
- `ModelRouter.resolve` 优先使用覆盖模型；覆盖为空时按 fast/strong 配置。
- API：
  - `GET /api/v1/internal/models/override`
  - `POST /api/v1/internal/models/override`
    `{"model":"deepseek-v4-pro","ttlSeconds":7200}`
  - `DELETE /api/v1/internal/models/override`
- 用户输入自动识别：
  - 出现“使用 v4 / 用 v4 / v4-pro / deepseek-v4” → 切到 v4；
  - 出现“换回 flash / 使用 flash / deepseek-flash” → 清除覆盖。
  - 检测点：Architect 启动、澄清回答、契约决策意见。

## 验证

- 容器实际环境：`DEEPSEEK_MODEL / MODEL_FAST_NAME / MODEL_STRONG_NAME` 均为
  `deepseek-flash`，`MODEL_V4_NAME=deepseek-v4-pro`。
- `ModelRouter` 对 `architect_contract / coder / architect_analyze / planner`
  默认全部解析为 flash。
- 覆盖 API 实测：POST 后 `active=true`、剩余 599s；DELETE 后恢复 inactive。
- `tests.test_model_override` 3 项通过。

## 边界

- 覆盖是**进程级**，影响该 Python AI Core 进程内所有 Run；重启后自动回到
  flash。
- TTL 到期自动回退；也可随时 DELETE 或说“换回 flash”。

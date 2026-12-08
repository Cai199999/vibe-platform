# 2026-12-08 · 契约修复提速与非安全上下文冻结修复

## 1. 契约修复慢（Architect `REPAIRING_CONTRACT`）

### 根因

- `DeepSeekArchitectLLM.revise_contract` 要求模型重写整份契约；
  输出通常 10–20KB，强模型解码占主要耗时。
- 修复合入时携带了完整 `visualDocument`，进一步放大输入 token。

### 修复

- 修复请求改为**局部补丁**：模型只输出发生变化的字段，未改字段从上一版
  继承；列表字段输出完整修正列表。
- 输入省略 `visualDocument`（由确定性构建器按最新 components 重建），
  超过 6000 字的 `contractMarkdown` 仅截断用于理解，未修改则继续沿用原文。
- `_merge_repair_payload` 兼容 snake_case，丢弃未知字段与模型返回的视觉树。
- 改用 `_invoke_json`，减少非 JSON 前后缀。
- `implementation_path` 缺失时按前端路由确定性补齐，不再触发一次模型重写。
- 修复耗时写入日志：`contract repair completed run=... duration_ms=...`。

### 实测（DeepSeek 真实调用，CRM 契约）

| 操作 | 耗时 | 输出字符 |
| --- | ---: | ---: |
| 整份契约重写（原行为） | 111.4s | 11,782 |
| 局部补丁修复（新行为） | **28.3s** | **997** |

其他契约字段（markdown、components、techStack）保持不变。

## 2. 业务审查启动失败（Web Crypto 不可用）

### 根因

`crypto.subtle` 只在安全上下文（HTTPS / `localhost`）可用。通过
`http://192.168.x.x:5173` 访问时 `subtle` 为 `undefined`，冻结直接抛
“当前浏览器不支持 contentHash 计算”。

### 修复

- `visualDocument.js` 新增纯 JS SHA-256（`sha256HexFallback`）；
  `sha256Hex` 优先用 Web Crypto，不可用或调用失败时自动回退。
- 结果仍为 `sha256:<64hex>`，与 Python 端一致的字段排除与稳定排序不变。
- 新增测试：标准向量（`""` / `abc`）与 `crypto.subtle` 缺失下的冻结。

### 验证

- 前端 **117** 项 + build 通过（新增 2 项）。
- Python Architect 回归 **66** 项通过。
- python-ai 已重建，Web/Python 健康检查 200。

## 边界

- 局域网 HTTP 下 `crypto.randomUUID` 也可能不可用；现有调用均有
  try/catch 回退，不受影响。
- 局部补丁仍受模型是否按字段返回影响；契约校验会继续兜底，最多 3 次。

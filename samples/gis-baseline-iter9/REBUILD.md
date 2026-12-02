# GIS 基线样本（iter9）重建说明

`platform_eval` 的溯源 / 交付两项读取本目录的**冻结构建产物**：

- `source/dist/`：真实 `vite build` 产物；
- `source/public/vibe-source-map.json`：构建期 `inspect_plugin` 生成的源码映射。

`dist/` 与源码映射被生成工程自身的 `.gitignore` 忽略，但基线样本需要
可复现的构建证据，因此这两个产物**以冻结 fixture 形式强制入仓**。
`source/node_modules/`、`source/data/` 仍不入仓。

## 重建步骤

```bash
cd samples/gis-baseline-iter9/source
npm ci --no-audit --no-fund
npm install --prefix server --no-audit --no-fund   # server 无 lockfile
npm run build
cp dist/vibe-source-map.json public/vibe-source-map.json
node scripts/dev.mjs &                               # API 3000 + Vite 5173
python3 ../../../scripts/gis_smoke_e2e.py --preview-url http://127.0.0.1:5173
python3 ../../../scripts/platform_eval.py --baseline
```

冒烟与平台自评报告分别写入 `reports/gis/smoke-*.json` 与
`reports/platform/`。截至 2026-12-02，平台自评 **97.0 A**，delivery /
traceability 均为 100。

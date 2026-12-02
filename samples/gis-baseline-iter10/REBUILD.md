# GIS 基线样本（iter10）重建说明

iter10 由当前 CodeGen 生成（`scripts/gis_baseline_e2e.py`，V0 → 冻结 →
BACKEND_BINDING → 全栈），并在契约装配修复后用修复后的契约恢复全栈，
生成了真实的 `src/UploadPanel.jsx` 与 `POST image-records` 调用。

`platform_eval` 的溯源 / 交付两项读取本目录的**冻结构建产物**：

- `source/dist/`：真实 `vite build` 产物；
- `source/public/vibe-source-map.json`：构建期 `inspect_plugin` 生成的源码映射。

`dist/` 与源码映射被生成工程自身的 `.gitignore` 忽略，但基线样本需要
可复现的构建证据，因此这两个产物**以冻结 fixture 形式强制入仓**。
`source/node_modules/`、`source/data/` 仍不入仓。

## 重建步骤

```bash
cd samples/gis-baseline-iter10/source
npm ci --no-audit --no-fund
npm install --prefix server --no-audit --no-fund   # server 无 lockfile
npm run build
cp dist/vibe-source-map.json public/vibe-source-map.json
PORT=3000 node server/index.js &
FULLSTACK_API_URL=http://127.0.0.1:3000 npx vite --port 5173
python3 ../../../scripts/gis_smoke_e2e.py --preview-url http://127.0.0.1:5173
python3 ../../../scripts/platform_eval.py --baseline
```

当前结果（2026-12-02）：GIS 可上线评测 **100 A**，证据链 **PASS**
（critical 0 / warnings 7），源码映射 **207/207**，冒烟 PASS。

#!/usr/bin/env python3
"""Live HTTP 验证：全栈 CODE 失败 → 澄清 → 同一 Run 断点恢复。

前置：
    docker compose up -d
    # 让 BackendCoder 在本次 Run 首次执行失败一次
    FULLSTACK_DIAGNOSTIC_FAIL_NODE=BackendCoder docker compose up -d python-ai
    AI_BASE_URL=http://127.0.0.1:8100 python3 scripts/fullstack_clarification_live_check.py

说明：
- 直连 Python AI Core（8100），因为断点恢复后需要 GET 事件流重连；
  BFF 只代理 POST /fullstack 的 SSE，没有暴露历史流 GET。
- Architect 使用 mock provider，全栈 Coder 为模板生成，不产生模型费用。
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import fullstack_generation_e2e_test as base  # noqa: E402

CLARIFY_TIMEOUT = float(os.environ.get("FULLSTACK_CLARIFY_TIMEOUT", "600"))
DIAGNOSTIC_TEXT = "FULLSTACK_DIAGNOSTIC_FAIL_NODE"


def start_fullstack_at_clarification(
    run_id: str, contract: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    # 必须用独立的 fsk_* runId：与 Architect run 共用会复用同一事件缓冲，
    # 首屏回放 Architect 历史事件，而不是全栈事件。
    payload = {
        "runId": run_id,
        "tenantId": "tenant_e2e",
        "projectId": f"project_{run_id}",
        "contractId": contract["contractId"],
        "contract": contract,
        "source": {"files": {"src/App.jsx": base.SOURCE_APP}},
        # mock Architect 把带 source.files 的契约判定为 EXISTING_SOURCE，
        # fullstack/frontend 会被门禁拒绝；backend 增量模式仍覆盖
        # DBA → Backend → 断点恢复的完整链路。
        "options": {
            "mode": "backend",
            "verifyBuild": True,
            "restartSandbox": True,
        },
    }
    try:
        return base.read_sse(
            base.FULLSTACK_PATH,
            payload,
            timeout=CLARIFY_TIMEOUT,
            extra_terminal_types={"fullstack.clarification.required"},
        )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"fullstack HTTP {exc.code}: {body[:2000]}", file=sys.stderr)
        raise


def answer_url(run_id: str, clarification_id: str) -> str:
    return (
        "/api/v1/internal/fullstack/runs/"
        f"{urllib.parse.quote(run_id)}/clarifications/"
        f"{urllib.parse.quote(clarification_id)}/answers"
    )


def last_seq(events: list[dict[str, Any]]) -> int:
    return max([0] + [int(event.get("seq") or 0) for event in events])


def main() -> int:
    if base.VIA_BFF:
        print(
            "请直连 AI Core：AI_BASE_URL=http://127.0.0.1:8100 "
            "（BFF 未暴露全栈事件流重连）",
            file=sys.stderr,
        )
        return 2

    started = time.monotonic()
    architect_run_id, contract, seq, _ = base.drive_to_fullstack_contract()
    confirmed = base.confirm_contract(architect_run_id, contract, seq)
    run_id = f"fsk_{architect_run_id}"
    print(f"contract confirmed architect={architect_run_id} fullstack={run_id}")

    events, terminal = start_fullstack_at_clarification(run_id, confirmed)
    if terminal.get("type") != "fullstack.clarification.required":
        payload = terminal.get("payload") or {}
        if terminal.get("type") == "fullstack.completed":
            print(
                f"全栈直接完成，未触发诊断注入；请以 {DIAGNOSTIC_TEXT}=BackendCoder "
                "重启 python-ai 后重试",
                file=sys.stderr,
            )
        else:
            print(
                f"预期澄清事件，实际 {terminal.get('type')}: "
                f"{json.dumps(payload, ensure_ascii=False)[:600]}",
                file=sys.stderr,
            )
        return 1

    payload = terminal["payload"]
    clarification = payload.get("clarification") or {}
    clarification_id = str(clarification.get("clarificationId") or f"fclr_{run_id}")
    base.check(
        payload.get("needsClarification") is True, "澄清事件缺少 needsClarification"
    )
    base.check(
        payload.get("failureKind") == "CODE",
        f"预期 failureKind=CODE，实际 {payload.get('failureKind')}",
    )
    print(
        "clarification required "
        f"id={clarification_id} kind={payload.get('failureKind')} "
        f"errorCode={payload.get('errorCode')}"
    )

    status, body = base.request_json(
        "POST",
        answer_url(run_id, clarification_id),
        {
            "answers": [
                {
                    "questionId": "e2e-purpose",
                    "prompt": "这个功能最终要帮用户完成什么？",
                    "text": "保留最小可运行闭环，后端修复后继续生成",
                }
            ],
            "comment": "状态变更必须保留，删除入口可以后置",
        },
    )
    base.check(status == 200, f"澄清提交失败 HTTP {status}: {body}")
    base.check(body.get("resumed") is True, f"未进入断点恢复: {body}")
    print(f"clarification answered resumed={body.get('resumed')}")

    resumed_events, final = base.read_sse(
        f"/api/v1/internal/fullstack/runs/{urllib.parse.quote(run_id)}/events/stream",
        after_seq=last_seq(events + [terminal]),
        timeout=CLARIFY_TIMEOUT,
        extra_terminal_types={"fullstack.clarification.required"},
    )
    all_events = events + [terminal] + resumed_events + [final]
    base.check(
        any(event.get("type") == "fullstack.resumed" for event in all_events),
        "事件流缺少 fullstack.resumed",
    )
    base.check(
        final.get("type") == "fullstack.completed",
        f"恢复后未完成: {final.get('type')} -> "
        f"{json.dumps(final.get('payload') or {}, ensure_ascii=False)[:600]}",
    )

    dba_starts = [
        event
        for event in all_events
        if event.get("type") == "fullstack.node.started"
        and (event.get("payload") or {}).get("node") == "DBACoder"
    ]
    base.check(len(dba_starts) == 1, f"DBACoder 应只执行 1 次，实际 {len(dba_starts)}")

    report = {
        "runId": run_id,
        "architectRunId": architect_run_id,
        "contractId": confirmed.get("contractId"),
        "sandboxId": (final.get("payload") or {}).get("sandboxId"),
        "failureKind": payload.get("failureKind"),
        "errorCode": payload.get("errorCode"),
        "clarificationId": clarification_id,
        "resumed": True,
        "dbaStarts": len(dba_starts),
        "finalStatus": (final.get("payload") or {}).get("status"),
        "elapsedSeconds": round(time.monotonic() - started, 1),
    }
    report_dir = ROOT / "reports" / "clarification"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"live-code-resume-{time.strftime('%Y%m%d-%H%M%S')}.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))
    print(f"report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

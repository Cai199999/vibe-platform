"""接受率抽样与留档。

从一次评测运行中抽样产物，生成可复核的检查项；复核人（人工或自动验收）
把 ACCEPT / REJECT 写回样本，计算接受率并输出报告。

设计约束：
  - 抽样确定性：同一 Run + 同一 seed 得到同一批产物；
  - 复核必须留下 reviewer 与时间，否则不接受；
  - 自动验收只标注 ``reviewerType=automated``，绝不冒充人工接受率。
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from ai_core.flywheel.models import utc_now

DEFAULT_CRITERIA = [
    "页面可打开且核心路径可操作",
    "表单 / 列表与契约字段一致",
    "数据真实落库（刷新后仍在）",
    "无阻塞错误或空白页",
]

_DECISIONS = {"ACCEPT", "REJECT"}


class AcceptanceError(Exception):
    """样本 / 复核参数不合法。"""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AcceptanceError(f"读取 {path} 失败: {exc}") from exc
    return payload if isinstance(payload, dict) else {}


def _load_records(run_dir: Path, summary: dict[str, Any]) -> list[dict[str, Any]]:
    records = summary.get("records")
    if isinstance(records, list) and records:
        return [item for item in records if isinstance(item, dict)]
    records = []
    for path in sorted(run_dir.glob("*/record.json")):
        records.append(_read_json(path))
    return records


def build_acceptance_sample(
    run_dir: str | Path,
    *,
    sample_size: int = 5,
    seed: int = 7,
) -> dict[str, Any]:
    """从 Run 产物中确定性抽样，生成待复核样本。"""
    directory = Path(run_dir)
    summary_path = directory / "summary.json"
    if not summary_path.exists():
        raise AcceptanceError(f"缺少 summary.json: {summary_path}")
    summary = _read_json(summary_path)
    records = _load_records(directory, summary)
    if not records:
        raise AcceptanceError("Run 没有任何产物记录")

    candidates = sorted(records, key=lambda item: str(item.get("id") or ""))
    size = max(1, min(int(sample_size), len(candidates)))
    selected = random.Random(seed).sample(candidates, size)

    artifacts: list[dict[str, Any]] = []
    for record in selected:
        task_id = str(record.get("id") or "")
        acceptance = record.get("acceptance") or {}
        checks = acceptance.get("checks") or {}
        artifacts.append(
            {
                "artifactId": f"{directory.name}:{task_id}",
                "taskId": task_id,
                "taskName": str(record.get("name") or task_id),
                "status": str(record.get("status") or ""),
                "evidence": {
                    "screenshot": str((record.get("artifacts") or {}).get("screenshot") or ""),
                    "previewUrl": str((record.get("artifacts") or {}).get("previewUrl") or ""),
                    "record": str((record.get("artifacts") or {}).get("record") or ""),
                    "liveText": str((record.get("artifacts") or {}).get("liveText") or ""),
                },
                "autoChecks": checks,
                "autoAccepted": bool(acceptance.get("autoAccepted")),
                "criteria": list(DEFAULT_CRITERIA),
                "review": {
                    "reviewer": "",
                    "reviewerType": "",
                    "decision": "PENDING",
                    "notes": "",
                    "reviewedAt": "",
                },
            }
        )

    sample = {
        "runDir": str(directory),
        "runId": directory.name,
        "generatedAt": utc_now(),
        "seed": int(seed),
        "artifacts": artifacts,
        "summary": {},
    }
    sample["summary"] = _recompute(sample)
    return sample


def record_review(
    sample: dict[str, Any],
    artifact_id: str,
    *,
    reviewer: str,
    decision: str,
    notes: str = "",
    reviewer_type: str = "human",
) -> dict[str, Any]:
    """写回一条复核结论并重新计算接受率。"""
    name = str(reviewer or "").strip()
    if not name:
        raise AcceptanceError("复核人不能为空")
    outcome = str(decision or "").strip().upper()
    if outcome not in _DECISIONS:
        raise AcceptanceError("decision 只能是 ACCEPT / REJECT")
    artifact = next(
        (item for item in sample.get("artifacts") or [] if item.get("artifactId") == artifact_id),
        None,
    )
    if artifact is None:
        raise AcceptanceError(f"未知产物 {artifact_id}")
    artifact["review"] = {
        "reviewer": name[:80],
        "reviewerType": str(reviewer_type or "human")[:32],
        "decision": outcome,
        "notes": str(notes or "")[:400],
        "reviewedAt": utc_now(),
    }
    sample["summary"] = _recompute(sample)
    return sample


def auto_review(sample: dict[str, Any], *, reviewer: str = "auto-eval") -> dict[str, Any]:
    """自动验收：只依据既有自动检查，并明确标注为 automated。"""
    for artifact in sample.get("artifacts") or []:
        if (artifact.get("review") or {}).get("decision") != "PENDING":
            continue
        checks = artifact.get("autoChecks") or {}
        passed = bool(artifact.get("autoAccepted")) and all(
            bool(value) for value in checks.values()
        )
        record_review(
            sample,
            str(artifact.get("artifactId")),
            reviewer=reviewer,
            decision="ACCEPT" if passed else "REJECT",
            notes=(
                "自动验收：全部 checks 通过；人工复核仍待完成"
                if passed
                else "自动验收：存在未通过检查；人工复核仍待完成"
            ),
            reviewer_type="automated",
        )
    return sample


def _recompute(sample: dict[str, Any]) -> dict[str, Any]:
    artifacts = sample.get("artifacts") or []
    reviewed = [
        item
        for item in artifacts
        if (item.get("review") or {}).get("decision") in _DECISIONS
    ]
    accepted = [
        item
        for item in reviewed
        if (item.get("review") or {}).get("decision") == "ACCEPT"
    ]
    automated = [
        item
        for item in reviewed
        if (item.get("review") or {}).get("reviewerType") == "automated"
    ]
    human_reviewed = len(reviewed) - len(automated)
    if not reviewed:
        status = "PENDING"
    elif len(reviewed) < len(artifacts):
        status = "IN_PROGRESS"
    else:
        status = "COMPLETE"
    return {
        "sampleSize": len(artifacts),
        "reviewed": len(reviewed),
        "accepted": len(accepted),
        "acceptanceRate": (
            round(len(accepted) / len(reviewed), 4) if reviewed else None
        ),
        "reviewStatus": status,
        "automatedReviews": len(automated),
        "humanReviews": human_reviewed,
        "humanAcceptance": "PENDING" if human_reviewed == 0 else status,
    }


def render_markdown(sample: dict[str, Any]) -> str:
    summary = sample.get("summary") or {}
    lines = [
        "# 接受率抽样报告",
        "",
        f"- Run: `{sample.get('runId')}`",
        f"- 生成时间: {sample.get('generatedAt')}",
        f"- 抽样数: {summary.get('sampleSize')}",
        f"- 已复核: {summary.get('reviewed')}",
        f"- 接受: {summary.get('accepted')}",
        f"- 接受率: {summary.get('acceptanceRate')}",
        f"- 人工接受率: {summary.get('humanAcceptance')}",
        f"- 自动复核: {summary.get('automatedReviews')} / 人工复核: {summary.get('humanReviews')}",
        "",
        "| 产物 | 任务 | 自动检查 | 复核人 | 类型 | 结论 | 备注 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for artifact in sample.get("artifacts") or []:
        review = artifact.get("review") or {}
        checks = artifact.get("autoChecks") or {}
        passed = sum(1 for value in checks.values() if bool(value))
        lines.append(
            "| {id} | {name} | {passed}/{total} | {reviewer} | {type} | {decision} | {notes} |".format(
                id=artifact.get("taskId"),
                name=artifact.get("taskName"),
                passed=passed,
                total=len(checks),
                reviewer=review.get("reviewer") or "",
                type=review.get("reviewerType") or "",
                decision=review.get("decision") or "PENDING",
                notes=str(review.get("notes") or "").replace("|", "/"),
            )
        )
    lines.append("")
    return "\n".join(lines)


__all__ = [
    "AcceptanceError",
    "DEFAULT_CRITERIA",
    "auto_review",
    "build_acceptance_sample",
    "record_review",
    "render_markdown",
]

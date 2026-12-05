"""评测回归对比 API。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ai_core.evaluation.regression import compare_latest, compare_reports

router = APIRouter(prefix="/api/v1/internal/evaluation", tags=["evaluation"])


class CompareRequest(BaseModel):
    current: dict[str, Any]
    baseline: dict[str, Any]
    currentVersion: str = ""
    baselineVersion: str = ""


def _safe_directory(directory: str) -> Path:
    path = Path(directory)
    if path.is_absolute() or ".." in path.parts:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "REGRESSION_PATH_INVALID",
                "message": "目录必须是仓库内相对路径",
            },
        )
    root = Path.cwd().resolve()
    resolved = (root / path).resolve()
    if root not in resolved.parents and resolved != root:
        raise HTTPException(
            status_code=400,
            detail={"code": "REGRESSION_PATH_INVALID", "message": "目录越界"},
        )
    return resolved


@router.post("/regression/compare")
def compare(payload: CompareRequest) -> dict[str, Any]:
    return compare_reports(
        payload.current,
        payload.baseline,
        current_version=payload.currentVersion,
        baseline_version=payload.baselineVersion,
    )


@router.get("/regression/latest")
def latest(
    directory: str = Query(default="reports/g1"),
    pattern: str = Query(default="stability_*.json"),
) -> dict[str, Any]:
    return compare_latest(_safe_directory(directory), pattern)

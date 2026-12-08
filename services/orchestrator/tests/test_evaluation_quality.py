"""RAG 召回评测、接受率抽样与记忆衰减。"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from ai_core.context_memory import ProjectMemory
from ai_core.evaluation.acceptance import (
    AcceptanceError,
    auto_review,
    build_acceptance_sample,
    record_review,
    render_markdown,
)
from ai_core.evaluation.rag_recall import (
    RagEvalError,
    evaluate_rag,
    load_query_set,
)


class _FakeProvider:
    name = "fake"

    def __init__(self, results: dict[str, list[tuple[str, str]]]) -> None:
        self.results = results

    def retrieve(self, query: str, *, top_k: int = 5, filters=None):
        return [
            SimpleNamespace(doc_id=doc_id, section=section, score=1.0)
            for doc_id, section in self.results.get(query, [])[:top_k]
        ]


class RagRecallTest(unittest.TestCase):
    def _query_set(self) -> dict:
        return {
            "version": "test-v1",
            "topK": 5,
            "queries": [
                {
                    "id": "q1",
                    "query": "幂等键",
                    "expected": {"docId": "api", "section": "7. 幂等"},
                },
                {
                    "id": "q2",
                    "query": "状态码",
                    "expected": {"docId": "api", "section": "3. 状态码"},
                },
                {
                    "id": "q3",
                    "query": "订单表",
                    "expected": {"docId": "db", "section": "4. 订单"},
                },
            ],
        }

    def test_recall_and_mrr(self) -> None:
        provider = _FakeProvider(
            {
                "幂等键": [("api", "文档 / 7. 幂等")],
                "状态码": [("other", "x / 1"), ("api", "文档 / 3. 状态码")],
                "订单表": [("db", "文档 / 4. 订单明细")],
            }
        )
        report = evaluate_rag(provider, self._query_set())
        self.assertEqual(report["metrics"]["hits"], 2)
        self.assertAlmostEqual(report["metrics"]["recallAtK"], 0.6667)
        self.assertAlmostEqual(report["metrics"]["mrr"], 0.5)
        self.assertEqual(report["comparison"]["status"], "NO_BASELINE")

    def test_baseline_regressions_are_reported(self) -> None:
        provider = _FakeProvider(
            {
                "幂等键": [("api", "文档 / 7. 幂等")],
                "状态码": [("other", "x / 1"), ("api", "文档 / 3. 状态码")],
                "订单表": [("db", "文档 / 4. 订单明细")],
            }
        )
        baseline = {
            "version": "test-v1",
            "metrics": {"recallAtK": 1.0, "mrr": 1.0},
            "perQuery": [
                {"id": "q1", "rank": 1},
                {"id": "q2", "rank": 1},
                {"id": "q3", "rank": 1},
            ],
        }
        report = evaluate_rag(provider, self._query_set(), baseline=baseline)
        self.assertEqual(report["comparison"]["status"], "REGRESSED")
        reasons = {
            item["id"]: item["reason"] for item in report["comparison"]["regressions"]
        }
        self.assertEqual(reasons.get("q2"), "rank_dropped")
        self.assertEqual(reasons.get("q3"), "hit_lost")

    def test_query_set_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queries.json"
            path.write_text(
                json.dumps(
                    {
                        "queries": [
                            {
                                "id": "dup",
                                "query": "a",
                                "expected": {"docId": "d", "section": "s"},
                            },
                            {
                                "id": "dup",
                                "query": "b",
                                "expected": {"docId": "d", "section": "s"},
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(RagEvalError):
                load_query_set(path)


class AcceptanceTest(unittest.TestCase):
    def _run_dir(self, root: Path) -> Path:
        run = root / "run_x"
        run.mkdir()
        records = [
            {
                "id": "todo",
                "name": "ToDo",
                "status": "PASSED",
                "acceptance": {"checks": {"uiFlow": True, "noPageErrors": True}},
                "artifacts": {"screenshot": "todo/live.png"},
            },
            {
                "id": "blog",
                "name": "Blog",
                "status": "PASSED",
                "acceptance": {"checks": {"uiFlow": True, "noPageErrors": False}},
                "artifacts": {"screenshot": "blog/live.png"},
            },
        ]
        (run / "summary.json").write_text(
            json.dumps(
                {
                    "records": [
                        {
                            **record,
                            "acceptance": {
                                **record["acceptance"],
                                "autoAccepted": all(
                                    record["acceptance"]["checks"].values()
                                ),
                            },
                        }
                        for record in records
                    ]
                }
            ),
            encoding="utf-8",
        )
        return run

    def test_sample_and_auto_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = self._run_dir(Path(tmp))
            sample = build_acceptance_sample(run, sample_size=2, seed=1)
            self.assertEqual(sample["summary"]["reviewStatus"], "PENDING")
            self.assertEqual(len(sample["artifacts"]), 2)
            auto_review(sample)
            summary = sample["summary"]
            self.assertEqual(summary["reviewed"], 2)
            self.assertEqual(summary["automatedReviews"], 2)
            self.assertEqual(summary["humanAcceptance"], "PENDING")
            self.assertEqual(summary["acceptanceRate"], 0.5)
            markdown = render_markdown(sample)
            self.assertIn("接受率", markdown)
            self.assertIn("auto-eval", markdown)

    def test_review_requires_reviewer_and_valid_decision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = self._run_dir(Path(tmp))
            sample = build_acceptance_sample(run, sample_size=1)
            artifact_id = sample["artifacts"][0]["artifactId"]
            with self.assertRaises(AcceptanceError):
                record_review(sample, artifact_id, reviewer="", decision="ACCEPT")
            with self.assertRaises(AcceptanceError):
                record_review(sample, artifact_id, reviewer="alice", decision="MAYBE")
            record_review(
                sample, artifact_id, reviewer="alice", decision="ACCEPT", notes="ok"
            )
            self.assertEqual(sample["summary"]["humanReviews"], 1)


class MemoryDecayTest(unittest.TestCase):
    def _memory(self, tmp: str, ledger=None) -> ProjectMemory:
        return ProjectMemory(tmp, "tenant", "project", decision_ledger=ledger)

    def _write_ledger(self, memory: ProjectMemory, ledger: dict) -> None:
        memory._ensure_dir()
        memory.preferences_path.write_text(
            json.dumps(ledger, ensure_ascii=False), encoding="utf-8"
        )

    def test_old_evidence_decays_and_loses_to_fresh_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            memory = self._memory(tmp)
            old = (datetime.now(timezone.utc) - timedelta(days=200)).isoformat()
            fresh = datetime.now(timezone.utc).isoformat()
            self._write_ledger(
                memory,
                {
                    "primary_color": {
                        "values": {
                            "purple": {"count": 3, "lastSeen": old, "label": "紫色"},
                            "blue": {"count": 1, "lastSeen": fresh, "label": "蓝色"},
                        }
                    }
                },
            )
            stable = memory.stable_preferences(min_evidence=1)
            self.assertEqual(stable["primary_color"]["value"], "blue")
            records = memory.resolve_conflicts()
            purple = next(
                item for item in records[0]["candidates"] if item["value"] == "purple"
            )
            # 200 天 ≈ 6.7 个半衰期，3 票只剩 <1 的有效票。
            self.assertLess(purple["effectiveCount"], 1.0)
            self.assertEqual(memory.stable_preferences(min_evidence=2), {})

    def test_conflict_resolution_is_traceable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            memory = self._memory(tmp)
            now = datetime.now(timezone.utc).isoformat()
            self._write_ledger(
                memory,
                {
                    "primary_color": {
                        "values": {
                            "purple": {"count": 2, "lastSeen": now, "label": "紫色"},
                            "blue": {"count": 3, "lastSeen": now, "label": "蓝色"},
                        }
                    }
                },
            )
            records = memory.resolve_conflicts()
            self.assertEqual(records[0]["chosen"], "blue")
            self.assertEqual(records[0]["reason"], "highest_effective_count")
            lines = memory.preference_decisions_path.read_text(
                encoding="utf-8"
            ).splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(
                json.loads(lines[0])["type"], "preference.conflict.resolved"
            )

    def test_stale_preferences_are_pruned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            memory = self._memory(tmp)
            old = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
            fresh = datetime.now(timezone.utc).isoformat()
            self._write_ledger(
                memory,
                {
                    "primary_color": {
                        "values": {
                            "purple": {"count": 1, "lastSeen": old, "label": "紫色"},
                            "blue": {"count": 5, "lastSeen": fresh, "label": "蓝色"},
                        }
                    }
                },
            )
            removed = memory.prune_preferences()
            self.assertEqual(removed[0]["value"], "purple")
            ledger = memory.read_preferences()
            self.assertNotIn("purple", ledger["primary_color"]["values"])
            self.assertIn("blue", ledger["primary_color"]["values"])

    def test_preference_decisions_enter_unified_ledger(self) -> None:
        from ai_core.decisions import DECISION_MEMORY_PREFERENCE, DecisionLedger

        with tempfile.TemporaryDirectory() as tmp:
            unified = DecisionLedger(Path(tmp) / "decisions")
            memory = self._memory(tmp, ledger=unified)
            now = datetime.now(timezone.utc).isoformat()
            old = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
            self._write_ledger(
                memory,
                {
                    "primary_color": {
                        "values": {
                            "purple": {"count": 2, "lastSeen": now, "label": "紫色"},
                            "blue": {"count": 3, "lastSeen": now, "label": "蓝色"},
                        }
                    },
                    "corner_style": {
                        "values": {
                            "sharp": {"count": 1, "lastSeen": old, "label": "直角"},
                            "rounded": {"count": 5, "lastSeen": now, "label": "圆角"},
                        }
                    },
                },
            )

            memory.resolve_conflicts()
            memory.prune_preferences()

            items = unified.list("tenant", limit=20, kind=DECISION_MEMORY_PREFERENCE)
            conflict = next(
                item
                for item in items
                if item["outcome"] == "SELECT"
                and item["subject"] == "preference:primary_color"
            )
            pruned = next(item for item in items if item["outcome"] == "PRUNE")
            self.assertEqual(conflict["subject"], "preference:primary_color")
            self.assertEqual(conflict["metadata"]["chosen"], "blue")
            self.assertEqual(conflict["metadata"]["projectId"], "project")
            self.assertEqual(len(conflict["alternatives"]), 2)
            self.assertEqual(pruned["subject"], "preference:corner_style")
            self.assertEqual(pruned["metadata"]["value"], "sharp")
            self.assertTrue(unified.verify("tenant")["valid"])

    def test_profile_and_summary_changes_are_traceable(self) -> None:
        from ai_core.decisions import DECISION_MEMORY_DOCUMENT, DecisionLedger

        with tempfile.TemporaryDirectory() as tmp:
            unified = DecisionLedger(Path(tmp) / "decisions")
            memory = self._memory(tmp, ledger=unified)

            memory.write_user_profile("偏好 React + Tailwind")
            memory.write_user_profile("偏好 React + Tailwind")  # 内容未变，不记
            memory.write_user_profile("偏好 Vue + Tailwind")
            memory.write_global_summary("第一版项目摘要")
            memory.write_global_summary("第二版项目摘要")

            items = unified.list("tenant", limit=20, kind=DECISION_MEMORY_DOCUMENT)
            profiles = [
                item for item in items if item["subject"].startswith("user_profile")
            ]
            summaries = [
                item for item in items if item["subject"].startswith("project_summary")
            ]
            self.assertEqual(len(profiles), 2, "重复写入相同画像不应产生台账")
            self.assertEqual(len(summaries), 2)

            initial = next(
                item for item in profiles if item["metadata"]["beforeChars"] == 0
            )
            changed = next(
                item for item in profiles if item["metadata"]["beforeChars"] > 0
            )
            self.assertEqual(initial["reason"], "initial_write")
            self.assertEqual(changed["reason"], "content_changed")
            self.assertEqual(
                changed["metadata"]["beforeHash"],
                initial["metadata"]["afterHash"],
            )
            self.assertEqual(changed["metadata"]["projectId"], "project")
            self.assertGreater(changed["metadata"]["afterChars"], 0)
            # 正文不应进入审计台账，只保留摘要与长度。
            self.assertNotIn("Vue", json.dumps(changed, ensure_ascii=False))
            self.assertTrue(unified.verify("tenant")["valid"])


if __name__ == "__main__":
    unittest.main()

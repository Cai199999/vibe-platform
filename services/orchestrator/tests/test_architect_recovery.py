"""AI Core 重启后，已生成的契约仍可确认。"""

from __future__ import annotations

import unittest
import uuid
from unittest.mock import patch

from ai_core.architect.service import ArchitectRunNotFoundError, ArchitectService
from ai_core.domain.architect import (
    ArchitectContract,
    ArchitectDecisionRequest,
    ArchitectSnapshotResponse,
)
from ai_core.persistence.run_store import MemoryRunStore


class ContractSnapshotRecoveryTest(unittest.TestCase):
    def _snapshot(self, run_id: str) -> ArchitectSnapshotResponse:
        contract = ArchitectContract(
            contract_id=f"ctr_{uuid.uuid4().hex[:10]}",
            run_id=run_id,
            app_shape="full_stack_system",
            confidence_score=0.9,
            contract_markdown="# 实施契约\n\n" + "可执行契约内容。" * 30,
            quality_tier="L2_STANDARD",
        )
        contract.status = "AWAITING_CONFIRMATION"
        return ArchitectSnapshotResponse(
            run_id=run_id,
            project_id="proj_recovery",
            project_name="恢复验证",
            status="AWAITING_CONTRACT_CONFIRMATION",
            output_phase="BACKEND_BINDING",
            app_shape="full_stack_system",
            contract=contract,
        )

    def test_confirm_from_snapshot_after_restart(self) -> None:
        run_id = f"arc_rec_{uuid.uuid4().hex[:10]}"
        snapshot = self._snapshot(run_id)
        contract = snapshot.contract
        store = MemoryRunStore()
        store.save_snapshot(
            "architect",
            run_id,
            snapshot.model_dump(mode="json", by_alias=True),
        )

        with (
            patch("ai_core.architect.service.get_run_store", return_value=store),
            patch("ai_core.architect.service.record_human_decision"),
        ):
            response = ArchitectService().decide_contract(
                run_id,
                contract.contract_id,
                ArchitectDecisionRequest(
                    contract_id=contract.contract_id,
                    decision="CONFIRM",
                    quality_tier="L3_PRODUCTION",
                ),
            )

        self.assertEqual(response.contract.status, "CONFIRMED")
        self.assertEqual(response.architect_run.status, "CONFIRMED")
        stored = store.load_snapshot("architect", run_id)
        self.assertEqual(stored["status"], "CONFIRMED")
        self.assertEqual(stored["contract"]["status"], "CONFIRMED")
        self.assertEqual(stored["contract"]["qualityTier"], "L3_PRODUCTION")
        self.assertIsNone(stored.get("errorCode"))

    def test_revise_still_requires_active_run(self) -> None:
        run_id = f"arc_rec_{uuid.uuid4().hex[:10]}"
        snapshot = self._snapshot(run_id)
        contract = snapshot.contract
        store = MemoryRunStore()
        store.save_snapshot(
            "architect",
            run_id,
            snapshot.model_dump(mode="json", by_alias=True),
        )

        with patch("ai_core.architect.service.get_run_store", return_value=store):
            with self.assertRaises(ArchitectRunNotFoundError):
                ArchitectService().decide_contract(
                    run_id,
                    contract.contract_id,
                    ArchitectDecisionRequest(
                        contract_id=contract.contract_id,
                        decision="REVISE",
                        comment="改一下接口",
                    ),
                )


if __name__ == "__main__":
    unittest.main()

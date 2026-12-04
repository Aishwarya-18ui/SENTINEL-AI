"""Repeatable RAG retrieval evaluation reporting Recall@1, Recall@3, MRR, and abstention."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from rag.rag_engine import retrieve_runbook

DATASET_PATH = PROJECT_ROOT / "rag" / "eval_dataset.json"


def evaluate_rag(dataset_path: Path = DATASET_PATH) -> dict[str, float | int]:
    """Run held-out evaluation and return measured Recall@1, Recall@3, MRR, and abstention."""
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    abstention_threshold = float(data.get("abstention_min_score", 0.16))
    supported = data["supported_queries"]
    unsupported = data["unsupported_queries"]

    r1_hits = 0
    r3_hits = 0
    rr_sum = 0.0

    for item in supported:
        matches = retrieve_runbook(item["query"], top_k=3, min_score=0.0)
        ids = [m["id"] for m in matches]
        expected = item["expected_id"]
        if ids and ids[0] == expected:
            r1_hits += 1
        if expected in ids:
            r3_hits += 1
            rank = ids.index(expected) + 1
            rr_sum += 1.0 / rank

    abstained = 0
    for item in unsupported:
        matches = retrieve_runbook(item["query"], top_k=3, min_score=abstention_threshold)
        if not matches:
            abstained += 1

    n_sup = len(supported) or 1
    n_unsup = len(unsupported) or 1
    return {
        "supported_total": len(supported),
        "unsupported_total": len(unsupported),
        "recall_at_1": round(r1_hits / n_sup, 4),
        "recall_at_3": round(r3_hits / n_sup, 4),
        "mrr": round(rr_sum / n_sup, 4),
        "abstention_rate": round(abstained / n_unsup, 4),
    }


class TestRAGEvaluation(unittest.TestCase):
    def test_held_out_retrieval_metrics_and_abstention(self) -> None:
        metrics = evaluate_rag()
        print(
            f"\n[RAG EVAL] Recall@1={metrics['recall_at_1']:.2%} | "
            f"Recall@3={metrics['recall_at_3']:.2%} | "
            f"MRR={metrics['mrr']:.4f} | "
            f"Abstention={metrics['abstention_rate']:.2%}"
        )
        self.assertGreaterEqual(metrics["recall_at_1"], 0.80)
        self.assertGreaterEqual(metrics["recall_at_3"], 0.90)
        self.assertGreaterEqual(metrics["mrr"], 0.85)
        self.assertEqual(metrics["abstention_rate"], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

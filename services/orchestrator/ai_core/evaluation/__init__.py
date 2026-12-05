"""离线评测：RAG 召回、接受率抽样等确定性度量。"""

from ai_core.evaluation.rag_recall import evaluate_rag, load_query_set

__all__ = ["evaluate_rag", "load_query_set"]

"""Architect RAG（Markdown + BM25）单元测试。

运行：

    cd services/orchestrator
    PYTHONPATH=. python -m unittest tests.test_rag -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_core.rag import RAGProviderError, get_rag_provider
from ai_core.rag.markdown import MarkdownRAGProvider


class MarkdownRAGTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1] / "knowledge" / "fullstack"
        self.provider = MarkdownRAGProvider(self.root)

    def test_retrieve_rest_api_norms(self) -> None:
        chunks = self.provider.retrieve("REST API 分页 接口 规范", top_k=3)
        self.assertTrue(chunks)
        self.assertTrue(all(chunk.content.strip() for chunk in chunks))
        self.assertEqual(
            [chunk.score for chunk in chunks],
            sorted((chunk.score for chunk in chunks), reverse=True),
        )
        self.assertTrue(any("rest" in chunk.path.lower() for chunk in chunks))

    def test_retrieve_database_schema(self) -> None:
        chunks = self.provider.retrieve("MySQL CREATE TABLE 外键 索引", top_k=3)
        self.assertTrue(chunks)
        joined = "\n".join(chunk.content for chunk in chunks)
        self.assertTrue("CREATE TABLE" in joined or "索引" in joined or "DDL" in joined)

    def test_field_level_query_hits_ddl_section(self) -> None:
        chunks = self.provider.retrieve("订单表需要哪些字段", top_k=5)
        self.assertTrue(chunks)
        self.assertEqual(chunks[0].section, "数据库 Schema 示例 / 4. 订单")
        # 字段名只进入索引词项，不应污染发给模型的正文。
        self.assertNotIn("表 orders 的字段", chunks[0].content)

    def test_citation_shape(self) -> None:
        chunk = self.provider.retrieve("全栈脚手架 目录结构", top_k=1)[0]
        citation = chunk.to_citation()
        self.assertEqual(
            set(citation),
            {"docId", "title", "section", "path", "score"},
        )
        self.assertGreaterEqual(citation["score"], 0)

    def test_empty_knowledge_dir_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            provider = MarkdownRAGProvider(tmp)
            with self.assertRaises(RAGProviderError):
                provider.retrieve("REST")

    def test_factory_rejects_unknown_provider(self) -> None:
        with self.assertRaises(RAGProviderError):
            get_rag_provider("pgvector")


class EnterpriseCorpusRAGTest(unittest.TestCase):
    """企业长文档语料的固定召回评测（不依赖 Chroma / 外部服务）。"""

    def setUp(self) -> None:
        orchestrator = Path(__file__).resolve().parents[1]
        self.provider = MarkdownRAGProvider(
            orchestrator / "knowledge" / "enterprise_docs"
        )
        self.query_path = (
            orchestrator / "config" / "rag_eval" / "enterprise_queries.json"
        )

    def test_enterprise_corpus_recall_meets_threshold(self) -> None:
        from ai_core.evaluation.rag_recall import evaluate_rag, load_query_set

        query_set = load_query_set(self.query_path)
        self.assertGreaterEqual(len(query_set["queries"]), 20)
        report = evaluate_rag(self.provider, query_set, top_k=5)
        self.assertGreaterEqual(report["metrics"]["recallAtK"], 0.9)
        self.assertGreaterEqual(report["metrics"]["mrr"], 0.85)


if __name__ == "__main__":
    unittest.main()

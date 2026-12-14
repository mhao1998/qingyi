"""检索升级单测：可替换 embedding、精排与回退路径。"""

from __future__ import annotations

import json
import math
import unittest
from unittest import mock

from app.services.retrieval import embedding as embedding_mod
from app.services.retrieval import rerank as rerank_mod
from app.services.retrieval.embedding import (
    HashingEmbeddingProvider,
    NoneEmbeddingProvider,
    OpenAIEmbeddingProvider,
)
from app.services.retrieval.local import LocalHybridBackend, _tokens
from app.services.retrieval.rerank import DashScopeReranker, NoneReranker
from app.eval.retrieval_eval import EXT_CASES_PATH, EXT_CORPUS_PATH, evaluate, evaluate_extended

MATERIALS = [
    {
        "id": "mat_white",
        "asset_type": "IMAGE_WHITE_BG",
        "object_key": "assets/white.jpg",
        "product_id": "prod_box",
        "tags_json": '["white", "background"]',
    },
    {
        "id": "mat_scene",
        "asset_type": "IMAGE_SCENE",
        "object_key": "assets/scene.jpg",
        "product_id": "prod_box",
        "tags_json": '["lifestyle", "scene"]',
    },
]


class FakeResponse:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


class ConstantEmbeddingProvider:
    """按文本里的关键词给固定向量，用来验证稠密层确实覆盖了词法。"""

    id = "custom"
    model = "custom-2d"

    def available(self) -> bool:
        return True

    def embed(self, texts):
        vectors = []
        for text in texts:
            lower = text.lower()
            if "白底" in text or "white" in lower:
                vectors.append([1.0, 0.0])
            elif "场景" in text or "scene" in lower or "lifestyle" in lower:
                vectors.append([0.0, 1.0])
            else:
                vectors.append([0.0, 0.0])
        return vectors


class FailingEmbeddingProvider(ConstantEmbeddingProvider):
    def embed(self, texts):
        return None


class FixedReranker:
    id = "fake-rerank"
    model = "fake"

    def __init__(self, scores):
        self._scores = scores

    def available(self) -> bool:
        return True

    def rerank(self, query, documents, top_n):
        return self._scores[: len(documents)]


class RetrievalUpgradeTest(unittest.TestCase):
    def test_chinese_query_is_tokenized_by_bigram(self) -> None:
        tokens = _tokens("宠物清洁场景图")

        self.assertIn("宠物", tokens)
        self.assertIn("物清", tokens)
        self.assertIn("场景", tokens)
        self.assertIn("景图", tokens)

    def test_extended_eval_set_is_large_and_consistent(self) -> None:
        corpus = json.loads(EXT_CORPUS_PATH.read_text(encoding="utf-8"))
        cases = json.loads(EXT_CASES_PATH.read_text(encoding="utf-8"))

        self.assertGreaterEqual(len(corpus), 200)
        self.assertGreaterEqual(len(cases), 100)
        material_ids = {item["id"] for item in corpus}
        self.assertEqual(len(material_ids), len(corpus), "素材 id 不能重复")
        for case in cases:
            self.assertTrue(set(case["expected_ids"]) <= material_ids)
            self.assertTrue(case["query"].strip())

    def test_extended_eval_runs_on_lexical_baseline(self) -> None:
        result = evaluate_extended("weighted")

        self.assertEqual(
            set(result),
            {"recall@5", "precision@5", "ndcg@5", "mrr", "hit_rate@5"},
        )
        self.assertGreaterEqual(result["recall@5"], 0.5)
        self.assertGreaterEqual(result["hit_rate@5"], 0.9)
        self.assertGreaterEqual(result["precision@5"], 0.0)

    def test_precision_and_hit_rate_on_small_case(self) -> None:
        cases = [
            {
                "query": "white background",
                "product_id": "prod_box",
                "expected_ids": ["mat_white"],
            }
        ]
        result = evaluate("weighted", cases=cases, materials=MATERIALS)

        self.assertEqual(result["recall@5"], 1.0)
        self.assertEqual(result["precision@5"], 0.5, "返回 2 条命中 1 条，Precision@5 应为 0.5")
        self.assertEqual(result["hit_rate@5"], 1.0)

        result_top1 = evaluate("weighted", cases=cases, materials=MATERIALS, top_k=1)
        self.assertEqual(
            set(result_top1),
            {"recall@1", "precision@1", "ndcg@1", "mrr", "hit_rate@1"},
        )
        self.assertEqual(result_top1["recall@1"], 1.0)
        self.assertEqual(result_top1["precision@1"], 1.0)

    def test_hashing_is_deterministic_and_normalized(self) -> None:
        provider = HashingEmbeddingProvider(64)

        first = provider.embed(["竞品价格"])[0]
        second = HashingEmbeddingProvider(64).embed(["竞品价格"])[0]

        self.assertEqual(first, second)
        self.assertAlmostEqual(1.0, math.sqrt(sum(value * value for value in first)), places=6)
        self.assertEqual(provider.model, "hashing-64d")

    def test_hashing_empty_text_has_no_vector(self) -> None:
        self.assertEqual(HashingEmbeddingProvider().embed(["   "]), [[]])

    def test_openai_embedding_requires_key(self) -> None:
        provider = OpenAIEmbeddingProvider("https://example.com/v1", "", "text-embedding-v3")

        self.assertFalse(provider.available())
        self.assertIsNone(provider.embed(["竞品"]))

    def test_openai_embedding_parses_and_caches(self) -> None:
        provider = OpenAIEmbeddingProvider(
            "https://dashscope.example/compatible-mode/v1", "key", "text-embedding-v3"
        )
        response = FakeResponse(
            200,
            {
                "data": [
                    {"index": 1, "embedding": [0.0, 5.0]},
                    {"index": 0, "embedding": [3.0, 4.0]},
                ]
            },
        )
        with mock.patch.object(embedding_mod.httpx, "post", return_value=response) as post:
            first = provider.embed(["竞品价格", "供应商报价"])
            second = provider.embed(["竞品价格"])

        self.assertEqual(post.call_count, 1, "第二次应命中进程内缓存")
        self.assertEqual(len(first), 2)
        self.assertAlmostEqual(0.6, first[0][0], places=6)
        self.assertAlmostEqual(0.8, first[0][1], places=6)
        self.assertEqual(second, [first[0]])

    def test_openai_embedding_returns_none_on_error(self) -> None:
        provider = OpenAIEmbeddingProvider("https://example.com/v1", "key", "text-embedding-v3")

        with mock.patch.object(embedding_mod.httpx, "post", return_value=FakeResponse(500, {})):
            self.assertIsNone(provider.embed(["竞品价格"]))

    def test_dashscope_reranker_maps_scores_by_index(self) -> None:
        reranker = DashScopeReranker("https://dashscope.example/rerank", "key", "gte-rerank-v2")
        response = FakeResponse(
            200,
            {
                "output": {
                    "results": [
                        {"index": 1, "relevance_score": 0.93},
                        {"index": 0, "relevance_score": 0.21},
                    ]
                }
            },
        )
        with mock.patch.object(rerank_mod.httpx, "post", return_value=response):
            scores = reranker.rerank("竞品价格", ["文档 A", "文档 B"], top_n=2)

        self.assertEqual(scores, [0.21, 0.93])

    def test_dashscope_reranker_falls_back_on_error(self) -> None:
        reranker = DashScopeReranker("https://dashscope.example/rerank", "key", "gte-rerank-v2")

        with mock.patch.object(rerank_mod.httpx, "post", return_value=FakeResponse(429, {})):
            self.assertIsNone(reranker.rerank("竞品价格", ["文档 A"], top_n=1))

    def test_embedding_layer_overrides_lexical_dense(self) -> None:
        backend = LocalHybridBackend(
            fusion_mode="weighted",
            embedding_provider=ConstantEmbeddingProvider(),
            reranker=NoneReranker(),
        )
        with mock.patch("app.services.retrieval.local.repo.get_materials", return_value=MATERIALS):
            hits = backend.search("纯白底图", top_k=2)

        self.assertEqual(hits[0].material_id, "mat_white")
        self.assertEqual(hits[0].dense_backend, "custom")
        self.assertGreater(hits[0].dense_score, hits[1].dense_score)

    def test_failed_embedding_falls_back_to_tf_cosine(self) -> None:
        backend = LocalHybridBackend(
            fusion_mode="weighted",
            embedding_provider=FailingEmbeddingProvider(),
            reranker=NoneReranker(),
        )
        with mock.patch("app.services.retrieval.local.repo.get_materials", return_value=MATERIALS):
            hits = backend.search("white background", top_k=2)

        self.assertEqual(hits[0].material_id, "mat_white")
        self.assertEqual(hits[0].dense_backend, "tf-cosine")

    def test_reranker_reorders_without_changing_fused_score(self) -> None:
        with mock.patch("app.services.retrieval.local.repo.get_materials", return_value=MATERIALS):
            baseline = LocalHybridBackend(
                fusion_mode="weighted",
                embedding_provider=NoneEmbeddingProvider(),
                reranker=NoneReranker(),
            ).search("white background", top_k=2)
            reranked = LocalHybridBackend(
                fusion_mode="weighted",
                embedding_provider=NoneEmbeddingProvider(),
                reranker=FixedReranker([0.1, 0.9]),
            ).search("white background", top_k=2)

        self.assertEqual(baseline[0].material_id, "mat_white")
        self.assertEqual(reranked[0].material_id, "mat_scene")
        self.assertEqual(reranked[0].rerank_backend, "fake-rerank")
        self.assertEqual(
            {hit.material_id: hit.score for hit in baseline},
            {hit.material_id: hit.score for hit in reranked},
            "精排只改顺序与 rerank_score，不改融合分",
        )


if __name__ == "__main__":
    unittest.main()

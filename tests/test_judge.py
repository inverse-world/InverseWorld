"""End-to-end optional judging against the local Chat Completions fixture."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import judge
import run
from bench.common import write_json, write_jsonl
from bench.score import read_reviews, summarize
from tests.test_pipeline import mock_api


class TestJudge(unittest.TestCase):
    def test_blind_review_resume_and_abstention(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            out = data / "run"
            (data / "media").mkdir()
            (data / "media/example.png").write_bytes(b"fixture")
            (data / "version.txt").write_text("pilot")
            ids = ["a", "b", "c"]
            write_jsonl(
                data / "questions.jsonl",
                [
                    {
                        "question_id": q,
                        "prompt": "Identify the object.",
                        "media": ["media/example.png"],
                    }
                    for q in ids
                ],
            )
            write_jsonl(
                data / "private/labels.jsonl",
                [
                    {
                        "question_id": q,
                        "answer": "cat",
                        "rubric": "Animal only earns half credit.",
                        "difficulty": "easy",
                    }
                    for q in ids
                ],
            )
            write_json(
                data / "private/rules.json",
                {"a": {"type": "exact"}, "b": {"type": "manual"}, "c": {"type": "manual"}},
            )
            with mock_api(iter(["cat", "animal", "uncertain"]), []) as url:
                run.main(
                    [
                        "--model",
                        "hidden-respondent",
                        "--base-url",
                        url,
                        "--data",
                        temp,
                        "--out",
                        str(out),
                        "--trials",
                        "1",
                        "--concurrency",
                        "1",
                        "--no-score",
                    ]
                )
            before = summarize(out, data, rules_only=True)
            self.assertEqual(before["pending"], 2)
            judge.export(out, data)
            calls = []

            def reply(req):
                prompt = req["messages"][0]["content"][0]["text"]
                case = json.loads(prompt.split("case.json\n")[-1])
                ok = case["submission"] == "animal"
                return json.dumps(
                    {
                        "case_id": case["case_id"],
                        "status": "scored" if ok else "needs_review",
                        "score": 0.5 if ok else None,
                        "reason": "rubric check",
                    }
                )

            env = {"INVERSEWORLD_JUDGE_API_KEY": "judge-fixture-key"}
            with mock_api(reply, calls) as url, patch.dict(os.environ, env):
                for _ in range(2):
                    judge.remote(out, "fixture-judge", url, "high")
            self.assertEqual(len(calls), 2)
            self.assertNotIn("hidden-respondent", json.dumps(calls))
            self.assertEqual(judge.apply(out), 2)
            self.assertEqual(read_reviews(out / "reviews.csv")[("b", 1)][:2], (0.5, "ai_review"))
            after = summarize(out, data)
            self.assertEqual(
                (after["automatic"], after["ai_reviewed"], after["pending"]), (1, 1, 1)
            )

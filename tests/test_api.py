"""Check media ordering, endpoint selection, and the public collection workflow."""

import csv
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import collect
import run
import submit
from bench.media import prepare
from bench.options import arguments, configure, secret
from examples.make_demo import make_demo
from tests.test_pipeline import mock_api


class TestAPI(unittest.TestCase):
    def test_zip_audio_preserves_order_without_exposing_names(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with zipfile.ZipFile(root / "data.zip", "w") as z:
                z.writestr("z/hidden-title.wav", b"first")
                z.writestr("__MACOSX/ignored", b"extra")
                z.writestr("a/next.mp3", b"second")
            content, notes = prepare(root, {"prompt": "Listen.", "media": ["data.zip"]})
            self.assertEqual([x["input_audio"]["format"] for x in content[1:]], ["wav", "mp3"])
            self.assertNotIn("hidden-title", json.dumps([content, notes]))
            self.assertFalse((root / "z").exists())

    def test_native_key_selection(self):
        env = {
            "INVERSEWORLD_API_KEY": "test-gateway",
            "INVERSEWORLD_BASE_URL": "https://gateway.example/v1",
            "GEMINI_API_KEY": "test-google",
            "DASHSCOPE_API_KEY": "test-provider",
        }
        with patch.dict(os.environ, env, clear=True), patch("bench.options.load_env"):
            for flags, expected in [
                (["qwen"], "test-gateway"),
                (["qwen", "--official"], "test-provider"),
                (["gemini"], "test-google"),
            ]:
                args = arguments(["--model", *flags])
                self.assertEqual(secret(args), expected)
                self.assertNotIn(expected, json.dumps(configure(args)))

    def test_first_run_downloads_inputs_once_and_resumes_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            old = Path.cwd()
            try:
                os.chdir(directory)
                make_demo(Path("source"))

                def fetch(folder, revision):
                    shutil.copytree("source/demo", folder)
                    (folder / "media/extra.png").write_bytes(b"unused")

                with (
                    patch("bench.dataset._fetch", side_effect=fetch) as hub,
                    mock_api(iter(["RIGHT"]), []) as url,
                ):
                    args = [
                        "--backend",
                        "gateway",
                        "--model",
                        "fixture",
                        "--trials",
                        "1",
                        "--base-url",
                        url,
                        "--out",
                        "runs/demo",
                    ]
                    self.assertEqual(run.main(args), 0)
                    self.assertEqual(run.main(args), 0)
                    self.assertFalse(Path("data/evaluation/media/extra.png").exists())
                    hub.assert_called_once()
            finally:
                os.chdir(old)

    def test_submit_then_grade_without_extra_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            old = Path.cwd()
            try:
                os.chdir(directory)
                make_demo(Path("data"))
                out = Path("runs/demo")
                requests = []
                with mock_api(iter(["RIGHT"]), requests) as url:
                    self.assertEqual(
                        run.main(
                            [
                                "--data",
                                "data/demo",
                                "--backend",
                                "gateway",
                                "--model",
                                "fixture",
                                "--trials",
                                "1",
                                "--base-url",
                                url,
                                "--out",
                                str(out),
                            ]
                        ),
                        0,
                    )
                submit.submit(out, Path("data/demo"))
                with zipfile.ZipFile("submissions/demo.zip") as z:
                    self.assertEqual(
                        set(z.namelist()),
                        {
                            "demo/config.json",
                            "demo/inputs.json",
                            "demo/responses.jsonl",
                            "demo/summary.json",
                        },
                    )
                score = ["--score", str(out), "--data", "data/demo-scoring"]
                self.assertEqual(run.main(score + ["--rules-only"]), 0)
                report = json.loads((out / "summary.json").read_text())
                self.assertEqual(report["scoring_engine"], "rules-3")
                self.assertTrue(report["rules_only"])
                collect.collect([out], Path("runs/main.csv"))
                self.assertEqual(len(requests), 1)
                with Path("runs/main.csv").open(encoding="utf-8-sig", newline="") as f:
                    self.assertEqual(float(next(csv.DictReader(f))["Avg. Score"]), 100)

                # A later review must not influence the automatic score.
                (out / "reviews.csv").write_text(
                    "question_id,trial,score,rubric_version,run_name\n"
                    f"demo,1,0.5,synthetic-v1,{report['run_name']}\n",
                    encoding="utf-8",
                )
                self.assertEqual(run.main(score), 0)
                self.assertEqual(json.loads((out / "scores.jsonl").read_text())["score"], 0.5)
                self.assertEqual(run.main(score + ["--rules-only"]), 0)
                self.assertEqual(json.loads((out / "scores.jsonl").read_text())["score"], 1)
            finally:
                os.chdir(old)

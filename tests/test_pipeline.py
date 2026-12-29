"""Behavior tests against a loopback Chat Completions server. No external calls."""

import json
import os
import tempfile
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Barrier, Event, Lock, Thread
from unittest.mock import patch

import run
from bench.common import read_jsonl, write_json, write_jsonl
from bench.profiles import HARNESSES, MODELS
from bench.score import grade, metrics
from bench.worker import parse_output, setup


@contextmanager
def mock_api(responses, calls):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            obj = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, obj))
            item = responses(obj) if callable(responses) else next(responses, 500)
            if isinstance(item, int):
                self.send_response(item)
                value = {"error": {"message": "synthetic service error", "type": "test"}}
            else:
                self.send_response(200)
                value = {
                    "id": "local",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "local-fixture",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": item},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 3, "total_tokens": 23},
                }
            body = json.dumps(value).encode()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with (
                patch.dict(
                    os.environ,
                    {"INVERSEWORLD_API_KEY": "loopback-fixture-key", "NO_PROXY": "*", "no_proxy": "*"},
                ),
                patch("bench.options.load_env"),
            ):
                yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()


class TestPipeline(unittest.TestCase):
    def test_resume_and_regrade(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "media").mkdir()
            (root / "media/001.png").write_bytes(b"test-image")
            (root / "version.txt").write_text("fixture")
            write_jsonl(
                root / "questions.jsonl",
                [{"question_id": "Q000", "prompt": "Pick A or B.", "media": ["media/001.png"]}],
            )
            write_jsonl(
                root / "private/labels.jsonl",
                [
                    {
                        "question_id": "Q000",
                        "answer": "B",
                        "rubric": "private-label",
                        "difficulty": "hard",
                    }
                ],
            )
            write_json(root / "private/rules.json", {"Q000": {"type": "exact"}})
            out = root / "result"
            calls = []
            with mock_api(iter([429, "B", 400, "B", "A"]), calls) as url, patch("run.time.sleep"):
                cmd = [
                    "--model",
                    "fixture",
                    "--data",
                    str(root),
                    "--out",
                    str(out),
                    "--base-url",
                    url,
                ]
                self.assertEqual(run.main(cmd), 2)
                self.assertEqual([r["trial"] for r in read_jsonl(out / "responses.jsonl")], [1])
                self.assertIsNone(json.loads((out / "summary.json").read_text())["metrics"])
                self.assertEqual(run.main(cmd), 0)
                self.assertEqual(run.main(cmd), 0)
                self.assertEqual(len(calls), 5)
                self.assertEqual(len(list(read_jsonl(out / "responses.jsonl"))), 3)
                self.assertAlmostEqual(
                    json.loads((out / "summary.json").read_text())["metrics"]["Avg. Score"], 66.6667
                )
                (out / "reviews.csv").write_text("question_id,trial,score\nQ000,3,1\n")
                self.assertEqual(run.main(["--data", str(root), "--score", str(out)]), 0)
                self.assertEqual(
                    json.loads((out / "summary.json").read_text())["metrics"]["Avg. Score"], 100
                )
                self.assertEqual(len(calls), 5)
                with self.assertRaisesRegex(ValueError, "Settings or inputs changed"):
                    run.main(cmd + ["--trials", "4"])
            for path, obj in calls:
                self.assertEqual(path, "/v1/chat/completions")
                (msg,) = obj["messages"]
                self.assertEqual(msg["content"][0]["text"], "Pick A or B.")
                self.assertNotIn("private-label", json.dumps(obj))
                self.assertNotIn("loopback-fixture-key", (out / "config.json").read_text())

    def test_local_cli_runs_each_trial_in_a_clean_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "media").mkdir()
            (root / "media/proof.wav").write_bytes(b"sample")
            (root / "version.txt").write_text("pilot")
            write_jsonl(
                root / "questions.jsonl",
                [
                    {
                        "question_id": qid,
                        "prompt": "Identify this sound.",
                        "media": ["media/proof.wav"],
                    }
                    for qid in ("Q001", "Q002")
                ],
            )
            cli = root / "local_cli.py"
            cli.write_text(
                """
import json,os,sys,pathlib
path=pathlib.Path
workspace=path.cwd()
home=path.home()
assert not (home/'prior-run').exists()
(home/'prior-run').touch()
assert sorted(x.name for x in workspace.iterdir())==['input']
assert path('input/001.wav').read_bytes()==b'sample'
assert sys.stdin.read()=='Identify this sound.\\n\\nAttached files (in order):\\ninput/001.wav'
patch=json.loads(path(sys.argv[sys.argv.index('--patch')+1]).read_text())
route=patch[0]['config']['providers']['evaluation']
import urllib.request
token=os.environ[route['apiKeyEnv']]
assert token!='loopback-fixture-key'
request=urllib.request.Request(route['baseURL']+'/chat/completions',
    data=json.dumps({'model':route['models'][0]['id'], 'messages':[]}).encode(),
    headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
with urllib.request.urlopen(request) as response:
    assert json.load(response)['choices'][0]['message']['content']=='sound'
assert not os.getenv('GEMINI_API_KEY') and not os.getenv('DEEPSEEK_API_KEY')
print(json.dumps({'type':'final','text':'sound','reason':{'kind':'completed'}}))
""",
                encoding="utf-8",
            )
            import sys

            out = root / "results"
            calls = []
            with (
                mock_api(iter(["sound"] * 6), calls) as url,
                patch("bench.install.media_tools", return_value=None),
                patch("bench.install.mac_image_libs", return_value=None),
                # The fake CLI is a temporary Python script, not a managed Node package.
                patch("bench.media_sandbox.prepare", side_effect=lambda home, cwd, cmd, *_: cmd),
                patch.dict(os.environ, {"GEMINI_API_KEY": "other"}),
                patch(
                    "run.resolve", return_value=([sys.executable, "-B", str(cli)], "local-test")
                ) as prepare,
            ):
                cli_args = [
                    "--model",
                    "deepseek",
                    "--base-url",
                    url,
                    "--data",
                    folder,
                    "--out",
                    str(out),
                ]
                self.assertEqual(run.main(cli_args + ["--one-round"]), 0)
                self.assertEqual(len(calls), 2)
                self.assertEqual(run.main(cli_args), 0)
                self.assertEqual([d["reasoning_effort"] for _, d in calls], ["max"] * 6)
                self.assertEqual(run.main(cli_args), 0)
                self.assertEqual(prepare.call_count, 2)
            self.assertEqual(
                [(r["question_id"], r["trial"]) for r in read_jsonl(out / "responses.jsonl")],
                [(q, n) for n in (1, 2, 3) for q in ("Q001", "Q002")],
            )
            self.assertEqual(
                json.loads((out / "summary.json").read_text())["status"], "ready_for_scoring"
            )
            self.assertNotIn("loopback-fixture-key", (out / "config.json").read_text())

    def test_parallel_gateway_saves_out_of_order_and_resumes_missing_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, out = Path(tmp), Path(tmp) / "out"
            (root / "media").mkdir()
            (root / "media/test.png").write_bytes(b"test")
            (root / "version.txt").write_text("fixture")
            ids = ["Q001", "Q002", "Q003", "Q004", "Q005"]
            write_jsonl(
                root / "questions.jsonl",
                [{"question_id": q, "prompt": q, "media": ["media/test.png"]} for q in ids],
            )
            lock, first_three, fourth = Lock(), Barrier(3, timeout=5), Event()
            running = peak = 0
            seen = []

            def reply(body):
                nonlocal running, peak
                q = body["messages"][0]["content"][0]["text"]
                with lock:
                    running += 1
                    peak = max(peak, running)
                    seen.append(q)
                    index = len(seen)
                try:
                    if index <= 3:
                        first_three.wait()
                    if q == "Q001" and index <= 3 and not fourth.wait(5):
                        return 500
                    if index == 4:
                        fourth.set()
                    return 400 if q == "Q002" and index <= 3 else "answer " + q
                finally:
                    with lock:
                        running -= 1

            with mock_api(reply, []) as url:
                args = [
                    "--model",
                    "fixture",
                    "--data",
                    tmp,
                    "--out",
                    str(out),
                    "--base-url",
                    url,
                    "--retries",
                    "0",
                ]
                self.assertEqual(run.main(args), 2)
                self.assertEqual(peak, 3)
                self.assertEqual(sorted(seen), ids)
                self.assertEqual(run.main(args + ["--one-round", "--concurrency", "1"]), 0)
                self.assertEqual(seen[len(ids) :], ["Q002"])
                records = list(read_jsonl(out / "responses.jsonl"))
                self.assertEqual(
                    [(r["trial"], r["question_id"], r["raw_response"]) for r in records],
                    [(1, q, "answer " + q) for q in ids],
                )

    def test_switch_harness_keeps_model_and_effort(self):
        with patch.dict(os.environ, {}, clear=True), patch("bench.options.load_env"):
            default = run.configure(run.arguments(["--model", "qwen"]))
            other = run.configure(run.arguments(["--model", "qwen", "--harness", "cc"]))
            self.assertEqual(
                (other["model_name"], other["reasoning_effort"]), ("qwen4-max", "xhigh")
            )
            self.assertEqual(default["run_name"], "Qwen4-Max + Qwen Code")
            self.assertEqual(other["run_name"], "Qwen4-Max + Claude Code")
            self.assertNotEqual(run.output_folder(default), run.output_folder(other))

    def test_claude_preapproves_shell_only_when_confined(self):
        spec = {
            "name": "claude",
            "key": "test-relay",
            "base": "http://127.0.0.1:8000/v1",
            "model": "glm-5.4",
            "effort": "max",
            "prompt": "Test",
            "files": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            for confined, mode in [(False, "acceptEdits"), (True, "dontAsk")]:
                _, _, argv, _ = setup(spec, Path(tmp), Path(tmp), confined=confined)
                self.assertEqual(argv[argv.index("--permission-mode") + 1], mode)
                self.assertEqual("Bash" in argv, confined)

    def test_rubrics(self):
        rule = {
            "type": "json_fields",
            "fields": {
                "a": {"value": "Y", "weight": 0.75, "ignore_case": True},
                "b": {"value": "ok", "weight": 0.25},
            },
        }
        label = {"answer": "abcd", "rubric": "fixture"}
        self.assertEqual(grade('{"a":"y"}', label, rule)[0], 0.75)
        self.assertEqual(grade('{"a":"Y","a":"X"}', label, rule)[0], 0)
        self.assertEqual(grade("analysis\nabcD", label, {"type": "text_similarity"}), (1, ""))
        self.assertEqual(grade("abce", label, {"type": "text_similarity"})[0], 0.75)
        self.assertIsNone(grade("A", label, {})[0])
        self.assertEqual(
            metrics({"q": [1, 0.75, 0.5]}, {"q": "easy"}, 3),
            {
                "Avg. Score": 75,
                "Easy": 33.3333,
                "Medium": None,
                "Hard": None,
                "Pass@1": 33.3333,
                "Pass@3": 100,
                "3/3 Success": 0,
            },
        )

    def test_repeated_results_and_denials_count_once(self):
        # CC emits the failed tool result before reporting its denial in the final event.
        call = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "private"}}
        result = {"type": "tool_result", "tool_use_id": "t1", "is_error": True}
        denial = {"tool_use_id": "t1", "tool_name": "Bash"}
        cc = [
            {"type": "assistant", "message": {"content": [call]}},
            {"type": "user", "message": {"content": [result]}},
            {"type": "assistant", "message": {"content": [call]}},
            {
                "type": "result",
                "subtype": "success",
                "result": "B",
                "permission_denials": [denial, denial],
            },
        ]
        # ZCode emits started, permission resolution, tool error and batch events.
        zcode = [
            {
                "type": "tool.updated",
                "payload": {"toolCallId": "t1", "kind": "started", "toolName": "Bash"},
            },
            {"type": "permission.resolved", "payload": {"toolCallId": "t1", "decision": "deny"}},
            {"type": "tool.updated", "payload": {"toolCallId": "t1", "kind": "error"}},
            {"type": "tool.updated", "payload": {"kind": "batch"}},
            {"type": "result", "response": "B"},
        ]
        for name, events in (("claude", cc), ("zcode", zcode)):
            row = parse_output(name, "\n".join(map(json.dumps, events)))
            self.assertEqual(row["tool_events"], [{"name": "Bash", "status": "denied"}])
            self.assertEqual(row["permission_denials"], 1)
            self.assertNotIn("private", json.dumps(row))

    def test_incomplete_tool_telemetry_and_recovery(self):
        pending = {"kind": "started", "toolName": "Read", "toolCallId": "p"}
        row = parse_output(
            "zcode",
            json.dumps(
                [{"type": "tool.updated", "payload": pending}, {"type": "result", "response": "A"}]
            ),
        )
        self.assertEqual(row["tool_stats"]["unknown"], 1)
        self.assertIsNone(row["permission_denials"])
        self.assertIsNone(row["tool_stats"]["succeeded"])
        events = [
            {"type": "tool_call", "callId": "x", "tool": "bash"},
            {
                "type": "tool_result",
                "callId": "x",
                "status": "completed",
                "result": "[exit code: 1]",
            },
            {"type": "tool_call", "callId": "y", "tool": "bash"},
            {"type": "tool_result", "callId": "y", "status": "completed", "result": "ok"},
            {"type": "final", "reason": {"kind": "completed"}, "text": "A"},
        ]
        recovered = parse_output("deepseek", "\n".join(map(json.dumps, events)))
        self.assertEqual(recovered["tool_stats"]["succeeded"], 1)
        self.assertEqual(recovered["tool_stats"]["failed"], 1)
        self.assertEqual(recovered["raw_response"], "A")

    def test_native_event_decoding(self):
        outputs = {
            "gemini": '{"status":"SUCCESS","response":"A"}',
            "deepseek": '{"type":"final","reason":{"kind":"completed"},"text":"A"}',
            "minimax": '{"type":"exec.completed","result":{"status":"succeeded","output":"A"}}',
            "qwen": '[{"type":"result","result":"A"}]',
            "glm": '{"type":"result","response":"A"}',
            "kimi": '{"role":"assistant","content":"first"}\n{"role":"assistant","content":"A"}',
        }
        with tempfile.TemporaryDirectory() as t:
            for name, raw in outputs.items():
                provider = MODELS[name]
                harness = provider.default_harness
                exe = HARNESSES[harness].binary
                spec = {
                    "name": harness,
                    "profile": name,
                    "model": provider.api_id,
                    "effort": provider.max_effort,
                    "prompt": "Choose",
                    "files": ["input/001.png"],
                    "key": "test-fixture-key",
                }
                _, _, args, stdin = setup(spec, Path(t), Path(t))
                self.assertEqual(args[0], exe)
                self.assertNotIn(spec["key"], " ".join(args))
                self.assertIn("input/001.png", " ".join(args) + stdin)
                self.assertEqual(parse_output(harness, raw)["raw_response"], "A")

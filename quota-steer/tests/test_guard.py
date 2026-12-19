import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "plugin" / "hooks"
sys.path.insert(0, str(ROOT))
import guard


class GuardTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.data = self.home / "data"
        self.sid = "chat-A"
        self.path = self.home / ("rollout-test-" + self.sid + ".jsonl")
        self.event = dict(hook_event_name="PreToolUse", turn_id="turn-1",
                          session_id=self.sid, transcript_path=str(self.path))
        self.native = Mock(return_value=False)

    def run_hook(self, **kwargs):
        return guard.handle({**self.event, **kwargs}, self.data, self.home, self.native)

    def prompt(self, text):
        return self.run_hook(hook_event_name="UserPromptSubmit", prompt=text)

    def sample(self, remaining=45, mins=10080, age=0, reset=3600, bucket="codex", secondary=None):
        stamp = dt.datetime.fromtimestamp(time.time()-age, dt.timezone.utc).isoformat()
        w = dict(used_percent=100-remaining, window_minutes=mins, resets_at=int(time.time()+reset))
        limits = dict(limit_id=bucket, primary=w, secondary=secondary)
        row = dict(type="event_msg", timestamp=stamp, payload=dict(type="token_count",rate_limits=limits))
        with self.path.open("a") as stream:
            print(json.dumps(row), file=stream)

    def test_threshold_once(self):
        self.sample()
        self.assertIn("45%", self.prompt("额度下限 40%")["reason"])
        self.assertEqual(self.run_hook(), {})
        self.sample(40)
        out = self.run_hook()
        self.assertEqual(out["hookSpecificOutput"], dict(hookEventName="PreToolUse",additionalContext=guard.NOTICE))
        self.assertNotIn("decision", out)
        self.assertEqual(self.run_hook(hook_event_name="PostToolUse"), {})
        self.assertEqual(self.prompt("继续"), {})
        self.assertIn("已提醒", self.prompt("额度状态")["reason"])
        self.native.assert_called_once_with(self.home, "chat-A", "turn-1", guard.NOTICE)

    def test_skip_over(self):
        self.sample()
        self.prompt("quota-steer 40 weekly")
        self.sample(38.8)
        out = self.run_hook(hook_event_name="PostToolUse")
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("38.8%", out["systemMessage"])

    def test_weekly_secondary(self):
        self.sample(85, 300, secondary=dict(used_percent=88,window_minutes=10080,resets_at=time.time()+200))
        self.assertIn("12%",self.prompt("额度下限 15")["reason"])
        self.assertIn("hookSpecificOutput",self.run_hook())

    def test_distinct_windows(self):
        self.sample(10, 300, secondary=dict(used_percent=55,window_minutes=10080,resets_at=time.time()+200))
        self.prompt("额度下限 40")
        self.assertEqual(self.run_hook(), {})
        for choice in ("5h","任一"):
            self.prompt("额度下限 40 "+choice)
            self.assertIn("10%", self.run_hook()["systemMessage"])

    def test_low_when_armed(self):
        self.sample(40)
        self.assertIn("已到下限", self.prompt("额度下限 ４０％")["reason"])
        self.assertIn("已开启", self.prompt("额度状态")["reason"])
        self.assertEqual(self.prompt("开始")["hookSpecificOutput"]["additionalContext"], guard.NOTICE)
        self.native.assert_not_called()

    def test_missing_bad_reset_and_stale(self):
        self.assertIn("尚无", self.prompt("额度下限 40")["reason"])
        self.assertEqual(self.run_hook(), {})
        for opts in (dict(age=901),dict(age=-40),dict(reset=-1),dict(mins=300),dict(remaining=-1),
                     dict(remaining=float("nan")),dict(remaining=101),dict(bucket="other",age=0)):
            self.sample(**{"remaining":5,**opts})
            self.assertEqual(self.run_hook(), {})
        self.sample(30)
        self.assertIn("hookSpecificOutput", self.run_hook())

    def test_malformed_lines_and_oversized_tail(self):
        self.prompt("额度下限 40")
        self.sample(25)
        with self.path.open("a") as f:
            f.write('bad token_count\n' + ("x"*72000) + '\n{"type":"token_count"')
        self.assertIn("hookSpecificOutput",self.run_hook())
        self.prompt("额度下限 40")
        with self.path.open("a") as f:
            f.write("x"*guard.MAX_TAIL)
        self.assertEqual(self.run_hook(),{})

    def test_native_success(self):
        self.sample(23)
        self.prompt("额度下限 40")
        self.native.return_value=True
        out=self.run_hook()
        self.assertNotIn("hookSpecificOutput", out)
        self.assertIn("原生 Steer",out["systemMessage"])
        self.assertEqual(self.run_hook(), {})

    def test_chat_isolation_off_and_subagent(self):
        self.sample(0)
        self.prompt("额度下限 40")
        self.assertEqual(self.run_hook(session_id="chat-B"),{})
        self.assertEqual(self.run_hook(agent_id="child"),{})
        self.assertEqual(self.run_hook(transcript_path=None),{})
        self.assertEqual(self.run_hook(session_id="../chat-A"),{})
        self.assertEqual(self.run_hook(transcript_path=str(self.home/"wrong.jsonl")), {})
        self.assertIn("已关闭", self.prompt("关闭额度提醒")["reason"])
        self.assertEqual(self.run_hook(),{})

    def test_controls_exact_and_fail_open(self):
        self.assertEqual(self.prompt("例子：额度下限 40"),{})
        self.assertEqual(self.prompt("额度下限 40\n做点事"),{})
        self.assertEqual(self.prompt("请把额度下限 40 改成 20"),{})
        for v in ("0","100","1234"):
            self.assertIn("1–99", self.prompt("额度下限 "+v)["reason"])
        self.assertFalse(self.data.exists())

    def test_native_rejects_wrong_turn_and_timeout(self):
        with patch.object(Path, "is_socket", return_value=True), \
             patch.object(Path, "stat", return_value=Mock(st_uid=os.getuid())), \
             patch.object(guard, "LocalServer") as client:
            ws = client.return_value
            for result, ok in (({"turnId": "turn-2"},False), (None,False),
                               (TimeoutError(),False), ({"turnId":"turn-1"},True)):
                ws.request.side_effect = [{"userAgent": "test"},result]
                self.assertEqual(guard.send_native(self.home,self.sid,"turn-1"), ok)
                ws.request.assert_called_with(2, "turn/steer", {
                    "threadId":self.sid, "expectedTurnId":"turn-1",
                    "input":[{"type":"text","text":guard.NOTICE}]})
                ws.close.assert_called()
            self.assertFalse(guard.send_native(self.home,self.sid,None))

    def test_exact_command_not_a_tool_block(self):
        self.sample(35)
        self.assertEqual(self.prompt("额度下限 40")["decision"], "block")
        out = self.run_hook()
        self.assertNotIn("decision",out)
        self.assertNotIn("permissionDecision",out["hookSpecificOutput"])
        self.assertNotIn("continue",out)
        self.assertIn("已开启",self.prompt("额度下限 20")["reason"])
        self.assertEqual(self.run_hook(), {})

    def test_parallel_boundary(self):
        self.prompt("额度下限 40")
        self.sample(40)
        env = dict(os.environ,PLUGIN_DATA=str(self.data),CODEX_HOME=str(self.home))
        workers = [subprocess.Popen([sys.executable,"-I","-B",str(ROOT/"guard.py")],
                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,env=env) for _ in range(8)]
        for p in workers:
            p.stdin.write(json.dumps(self.event).encode())
            p.stdin.close()
        results = []
        for p in workers:
            with p:
                results.append(json.load(p.stdout))
        self.assertEqual(sum("hookSpecificOutput" in x for x in results),1)
        self.assertTrue(all(p.returncode==0 for p in workers))


if __name__ == "__main__":
    unittest.main()

import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "bin/quota-steer"
HOOK = ROOT / "plugin/hooks/guard.py"
SID = "01234567-1234-1234-1234-123456789abc"


class TestCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.home), CODEX_THREAD_ID=SID)
        self.env.pop("PLUGIN_DATA", None)
        self.path = self.fixture(SID)
        self.data = self.home / "plugins/data/quota-steer-quota-steer-local"

    def fixture(self,sid,source="cli"):
        folder = self.home / "sessions/2026/08/12"
        folder.mkdir(parents=True,exist_ok=True)
        path = folder / f"rollout-test-{sid}.jsonl"
        info = {"id":sid,"cwd":str(self.home),"source":source}
        path.write_text(json.dumps(dict(type="session_meta",payload=info))+"\n")
        self.sample(path,55)
        return path

    def sample(self,path,used):
        w = dict(used_percent=used,window_minutes=10080,resets_at=time.time()+600)
        payload = dict(type="token_count",rate_limits=dict(limit_id="codex",primary=w))
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with path.open("a") as f:
            print(json.dumps(dict(type="event_msg",payload=payload,timestamp=stamp)),file=f)

    def cli(self,*args,ok=True):
        p = subprocess.run([str(CLI),*args],cwd=self.home,env=self.env,text=True,capture_output=True)
        self.assertEqual(p.returncode,0 if ok else 2,p.stderr)
        return p.stdout+p.stderr

    def test_set_hook_status_off(self):
        self.assertIn("提醒已关闭",self.cli("status"))
        self.assertIn("45%",self.cli("set","40"))
        self.sample(self.path,60)
        value = subprocess.check_output([sys.executable,"-IB",str(HOOK)],
            input=json.dumps(dict(session_id=SID,transcript_path=str(self.path),hook_event_name="PostToolUse")),
            env=dict(self.env,PLUGIN_DATA=str(self.data)),text=True)
        self.assertEqual(json.loads(value)["hookSpecificOutput"]["additionalContext"],"模型额度达到下限，请尽快结束工作")
        self.assertIn("已提醒",self.cli("status"))
        self.assertIn("已关闭",self.cli("off"))
        self.assertIn("已关闭",self.cli("status"))

    def test_select_thread(self):
        del self.env["CODEX_THREAD_ID"]
        self.assertIn(SID,self.cli("status"))
        sid2=SID.replace("01234567","01234568")
        self.fixture(sid2)
        self.fixture(SID.replace("01234567","01234569"),{"subagent":{}})
        self.assertIn("唯一",self.cli("set","40",ok=False))
        self.assertIn("唯一",self.cli("set","40","-t","0123",ok=False))
        self.assertFalse(self.data.exists())
        self.assertIn(SID,self.cli("set","40","-t","01234567"))
        self.assertIn("已关闭",self.cli("status","--thread",sid2))
        self.assertIn(sid2,self.cli("set","20","--latest","--window","5h"))
        self.assertIn("5h",self.cli("status","--latest"))
        self.assertEqual(len(self.cli("list").splitlines()),2)

    def fire(self):
        value = subprocess.check_output([sys.executable,"-IB",str(HOOK)],
            input=json.dumps(dict(session_id=SID,transcript_path=str(self.path),hook_event_name="PreToolUse")),
            env=dict(self.env,PLUGIN_DATA=str(self.data)),text=True)
        return json.loads(value).get("hookSpecificOutput",{}).get("additionalContext")

    def test_custom_and_replacement(self):
        self.cli("set","40","--latest","--message","第一版")
        custom = "完成当前检查后总结。\n保留 40% 和 $HOME，别运行 $(echo hello)"
        self.cli("message","--latest",custom)
        self.assertIn(custom,self.cli("status"))
        self.assertIsNone(self.fire())
        self.sample(self.path,60)
        self.assertEqual(self.fire(),custom)
        self.cli("message","修改文案无需重新触发")
        self.assertIsNone(self.fire())
        self.assertIn("已提醒",self.cli("status"))
        self.cli("set","40")
        self.assertEqual(self.fire(),"修改文案无需重新触发")

    def test_global_and_reset(self):
        self.cli("message","--global","全局收尾")
        self.assertIn("全局收尾",self.cli("message"))
        self.assertIn("已关闭",self.cli("status"))
        self.cli("set","40","-m","局部收尾")
        self.assertIn("局部收尾",self.cli("message"))
        self.assertIn("全局收尾",self.cli("message","--reset"))
        self.sample(self.path,63)
        self.assertEqual(self.fire(),"全局收尾")
        self.cli("message","--global","--reset")
        self.assertIn("模型额度达到下限",self.cli("message"))

    def test_invalid_and_preview(self):
        self.cli("set","40","-m","完整保留")
        for bad in (""," ","\x1b[1m","\t","a"*2001,"额度下限 25","quota-steer off"):
            self.cli("set","15","-m",bad,ok=False)
        self.cli("message","--reset","文本",ok=False)
        self.assertIn("完整保留",self.cli("test","--latest"))
        self.assertIn("40%",self.cli("status"))
        self.sample(self.path,60)
        self.assertEqual(self.fire(),"完整保留")
        self.cli("off")
        self.assertIn("内置",self.cli("message"))

    def test_validation(self):
        self.cli("set","-1",ok=False)
        self.cli("set","101",ok=False)
        self.cli("set","40","--window","month",ok=False)
        self.assertFalse(self.data.exists())


if __name__ == "__main__":
    unittest.main()

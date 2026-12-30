"""Offline regression suite. No keys or network required."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

p=Path(sys.argv.pop(1)) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/"aikun666/scripts/setup.py"
spec=importlib.util.spec_from_file_location("helper",p)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
mockkey="test-only-do-not-use"
ids=[v[0] for v in m.GROUPS.values()]

def reply(k,body=None):
    if body is None:
        return {"data":[{"id":i} for i in ids+["grok-imagine","fake","gpt-image"]]}
    msg={"content":"OK","tool_calls":[{"function":{"name":"ping"}}]}
    return {"model":body["model"],"choices":[{"message":msg}]}

class Cases(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h=Path(self.tmp.name)
        (self.h/".workbuddy").mkdir()
        self.path=m.location(home=self.h)
        self.call=patch.object(m,"call",side_effect=reply)
        self.fake=self.call.start()
        self.addCleanup(self.call.stop)
    def put(self,obj):
        raw=json.dumps(obj,ensure_ascii=False).encode()
        self.path.write_bytes(raw)
        return raw
    def test_standalone(self):
        p=m.standalone_path(self.h,True)
        token=m.setup(p,mockkey,ids[:1]).split()[-1]
        self.assertEqual(list(m.configured(p)),ids[:1])
        self.assertEqual(m.ask(p,ids[0],"问候")["untrusted_text"],"OK")
        self.assertEqual(self.fake.call_args.args[1]["messages"],[{"role":"user","content":"问候"}])
        self.assertFalse(self.path.exists())
        m.restore(p,token)
        self.assertFalse(p.exists())
    def test_unconfigured(self):
        p=m.standalone_path(self.h,True)
        m.setup(p,mockkey,ids[:1])
        for mid,prompt in [(ids[1],"hi"),(ids[0],""),(ids[0],"A"*32001),("fake","hi")]:
            with self.assertRaises(m.Stop):m.ask(p,mid,prompt)
        self.assertEqual(self.fake.call_count,1)
    def test_redact(self):
        p=m.standalone_path(self.h,True)
        m.setup(p,mockkey,ids[:1])
        self.fake.side_effect=lambda *a:{"model":ids[0],"choices":[{"message":{"content":mockkey}}]}
        self.assertNotIn(mockkey,str(m.ask(p,ids[0],"hi")))
    def test_web(self):
        with patch.object(m.webbrowser,"open_new_tab",return_value=True) as browser:
            for action in m.PAGES:
                result=m.visit(action)
                self.assertIn("https://aikun666.com/api",result)
                browser.assert_called_with(m.PAGES[action][0])
            self.assertEqual(browser.call_count,6)
        self.assertFalse(self.fake.called)
        self.assertFalse(self.path.exists())
    def test_offline_link(self):
        with patch.object(m.webbrowser,"open_new_tab",side_effect=OSError):
            self.assertIn("https://aikun666.com/api/console/keys",m.visit("keys"))
    def test_quota(self):
        self.assertTrue(m.quota({"error":{"code":"insufficient_quota"}}))
        self.assertFalse(m.quota({"error":{"type":"rate_limit_error"}}))
    def test_start(self):
        with patch.object(sys,"argv",["setup.py","start","--agent"]),patch.object(m,"gui") as gui:
            m.main()
            gui.assert_called_once_with(True,True)
    def test_account(self):
        self.assertEqual([v[0] for v in m.candidates(mockkey).values()],ids)
        self.fake.return_value={}
        self.fake.side_effect=lambda key:{"data":[{"id":ids[2]}]}
        self.assertEqual(sum(m.candidates(mockkey).values(),[]),[ids[2]])
    def test_create(self):
        token=m.setup(self.path,mockkey,ids).split()[-1]
        self.assertEqual(self.fake.call_count,4)
        self.assertEqual(len(json.loads(self.path.read_bytes())["models"]),4)
        m.restore(self.path,token)
        self.assertFalse(self.path.exists())
    def test_preserve(self):
        raw=self.put({"models":[{"id":"本地","apiKey":"fake"}],"availableModels":["本地"],"default":"本地"})
        token=m.setup(self.path,mockkey,ids,True).split()[-1]
        doc=json.loads(self.path.read_bytes())
        self.assertEqual(doc["default"],"本地")
        self.assertEqual(doc["availableModels"],["本地"]+ids)
        self.assertTrue(all(x["supportsToolCall"] for x in doc["models"][1:]))
        self.assertEqual(self.fake.call_count,8)
        m.restore(self.path,token)
        self.assertEqual(self.path.read_bytes(),raw)
    def test_array(self):
        row={"id":ids[0],"url":"https://example.invalid"}
        self.put([row])
        m.setup(self.path,mockkey,ids)
        self.assertEqual(self.fake.call_count,3)
        self.assertEqual(json.loads(self.path.read_bytes())[0],row)
        with self.assertRaises(m.Stop):m.setup(self.path,mockkey,ids)
        self.assertEqual(self.fake.call_count,3)
    def test_bad(self):
        for raw in [b'{"models":[',b'{"models":[],"models":[]}',b'{}',b'{"models":[{}]}',b'{"models":[],"availableModels":[2]}',b'']:
            self.path.write_bytes(raw)
            with self.assertRaises(m.Stop):m.setup(self.path,mockkey,ids)
            self.assertEqual(self.path.read_bytes(),raw)
        self.assertFalse(self.fake.called)
    def test_preserve_all_visible(self):
        self.put({"models":[],"availableModels":[]})
        m.setup(self.path,mockkey,ids)
        self.assertEqual(json.loads(self.path.read_bytes())["availableModels"],[])
    def test_modified(self):
        token=m.setup(self.path,mockkey,ids).split()[-1]
        raw=self.put([{"id":"new"}])
        with self.assertRaises(m.Stop):m.restore(self.path,token)
        self.assertEqual(self.path.read_bytes(),raw)
    def test_invalid_reply(self):
        for obj in [{"model":"wrong","choices":[{"message":{"content":"OK"}}]},{"model":ids[0]},{}]:
            self.fake.side_effect=lambda *a:obj
            with self.assertRaises(m.Stop):m.setup(self.path,mockkey,ids)
            self.assertFalse(self.path.exists())
    def test_partial_failure(self):
        self.fake.side_effect=[reply(None,{"model":ids[0]}),m.Stop("HTTP 429")]
        with self.assertRaises(m.Stop):m.setup(self.path,mockkey,ids)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.fake.call_count,2)
    def test_backup(self):
        self.put([])
        t=m.setup(self.path,mockkey,ids).split()[-1]
        (self.path.parent/("aikun-"+t+".bak")).write_bytes(b"{}")
        with self.assertRaises(m.Stop):m.restore(self.path,t)
    def test_ambiguous(self):
        (self.h/".workbuddy-ai").mkdir()
        with self.assertRaises(m.Stop):m.location(home=self.h)
        self.assertEqual(m.location(".workbuddy",self.h),self.path)
        with self.assertRaises(m.Stop):m.location("../",self.h)
    def test_redirect(self):
        with self.assertRaises(m.Stop):m.NoRedirect().redirect_request()
    def test_incorrect_tool(self):
        self.fake.side_effect=lambda *a:{"model":ids[0],"choices":[{"message":{"content":"OK"}}]}
        with self.assertRaises(m.Stop):m.setup(self.path,mockkey,ids[:1],True)
        self.assertFalse(self.path.exists())
    def test_concurrent(self):
        def change(k,body):
            self.put([{"id":"else"}])
            return reply(k,body)
        self.fake.side_effect=change
        with self.assertRaises(m.Stop):m.setup(self.path,mockkey,ids)
        self.assertEqual(json.loads(self.path.read_bytes())[0]["id"],"else")
if __name__=="__main__":
    unittest.main(verbosity=2)

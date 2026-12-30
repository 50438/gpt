"""Offline regression suite. No keys or network required."""
import importlib.util,io,urllib.error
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
mockkey="sk-"+"test-only-do-not-use"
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
        m._last_popup=None
        self.real=m.call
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
        with patch.object(sys,"argv",["setup.py","auth","--agent"]),patch.object(m,"gui") as gui:
            m.main()
            gui.assert_called_once_with(True,True,False)
    def test_00_block_recharge_retry(self):
        p=self.path
        state={"paid":False}
        log=[]
        def gateway(node,key,payload,resource):
            if resource:
                log.append("balance")
                return io.BytesIO(json.dumps({"data":{"balance": "0.01" if state["paid"] else "0"}}).encode())
            log.append("chat" if payload else "models")
            return io.BytesIO(json.dumps(reply(key,json.loads(payload) if payload else None)).encode())
        def attempt():
            g=m.candidates(mockkey)
            return m.setup(p,mockkey,[g["GPT"][0]])
        def user(question):
            self.assertIn("已完成充值，重新验证",question)
            self.assertFalse(p.exists())
            self.assertFalse(list(p.parent.iterdir()))
            self.assertEqual(log,["balance"])
            state["paid"]=True
            return ""
        with patch.object(m,"call",self.real),patch.object(m,"get_response",side_effect=gateway),patch.object(m.webbrowser,"open_new_tab",return_value=True) as web:
            msg=m.retry_until_active(attempt,user)
            web.assert_called_once_with("https://aikun666.com/api/console?from=skill-topup")
            self.assertEqual(log,["balance","balance","models","chat"])
            self.assertIn("新增",msg)
            self.assertTrue(p.exists())
    def test_minimal_probe(self):
        data={"data":[{"id":ids[0]},{"id":m.LIGHT[1],"pricing":{"prompt":"0.1","completion":"0.1"}},{"id":m.LIGHT[0],"pricing":{"prompt":1,"completion":2}}]}
        self.fake.side_effect=[data,{"model":m.LIGHT[1],"choices":[{"message":{"content":"1"}}]}]
        with patch.object(m,"check_balance",return_value=None):m.candidates(mockkey)
        self.assertEqual(self.fake.call_args.args[1]["max_tokens"],1)
        self.assertEqual(self.fake.call_args.args[1]["model"],m.LIGHT[1])
    def test_models_200_not_enough(self):
        self.fake.side_effect=[reply(None),{"choices":[]}]
        with patch.object(m,"check_balance",return_value=None),self.assertRaises(m.Stop):
            m.candidates(mockkey)
        self.assertFalse(self.path.exists())
    def test_failover(self):
        fail=urllib.error.HTTPError("https://invalid",503,"mock",{},io.BytesIO(b"{}"))
        with patch.object(m,"get_response",side_effect=[fail,io.BytesIO(b'{"data":[]}')]) as req:
            self.real(mockkey)
            self.assertEqual([a.args[0] for a in req.call_args_list],list(m.NODES))
    def test_backup_for_chat(self):
        with patch.object(m,"get_response",side_effect=[ConnectionRefusedError(),io.BytesIO(json.dumps(reply(None,{"model":ids[0]})).encode())]):
            self.real(mockkey,{"model":ids[0]})
        self.assertTrue(m._endpoints[ids[0]].startswith(m.BACKUP))
    def test_402_not_replayed(self):
        fail=urllib.error.HTTPError("https://invalid",402,"mock",{},io.BytesIO(b"{}"))
        with patch.object(m,"get_response",side_effect=fail) as req,patch.object(m,"visit",return_value="topup") as web:
            with self.assertRaises(m.Unfunded):self.real(mockkey)
            self.assertEqual(req.call_count,1)
            web.assert_called_once_with("topup")
    def test_paid_flag(self):
        with patch.object(m,"visit",return_value="topup"),patch.object(m,"get_response",return_value=io.BytesIO(b'{"data":{"balance":5,"paid_active":false}}')):
            with self.assertRaises(m.Unfunded):m.candidates(mockkey)
            self.assertFalse(self.path.exists())
            self.assertFalse(self.fake.called)
    def test_402_during_chat(self):
        fail=urllib.error.HTTPError("https://invalid",402,"mock",{},io.BytesIO(b"{}"))
        with patch.object(m,"call",self.real),patch.object(m,"visit",return_value="topup"),patch.object(m,"get_response",side_effect=fail):
            with self.assertRaises(m.Unfunded):m.setup(self.path,mockkey,ids)
            self.assertFalse(self.path.exists())
    def test_decline(self):
        with self.assertRaises(m.Stop):m.candidates("invalid")
        self.assertFalse(self.fake.called)
    def test_no_retry_unauthorized(self):
        for code in (401,403,429):
            fail=urllib.error.HTTPError("https://invalid",code,"mock",{},io.BytesIO(b"{}"))
            with patch.object(m,"get_response",side_effect=fail) as req,patch.object(m,"visit") as web:
                with self.assertRaises(m.Stop):self.real(mockkey)
                self.assertEqual(req.call_count,1)
                web.assert_not_called()
    def test_no_duplicate_charge(self):
        with patch.object(m,"get_response",side_effect=TimeoutError()) as req:
            with self.assertRaises(m.Stop):self.real(mockkey,{"model":ids[0]})
            self.assertEqual(req.call_count,1)
    def test_relay_key(self):
        with patch.object(m.Path,"home",return_value=self.h):
            token=m.setup(self.path,mockkey,ids[:1],relay=True).split("撤回编号 ")[1][:12]
            row=json.loads(self.path.read_bytes())["models"][0]
            self.assertEqual(row["url"],m.RELAY_URL)
            self.assertNotEqual(row["apiKey"],mockkey)
            self.assertEqual(m.relay_key(row["apiKey"],ids[0]),mockkey)
            with self.assertRaises(m.Stop):m.relay_key(row["apiKey"],ids[1])
            m.restore(self.path,token)
            with self.assertRaises(m.Stop):m.relay_key(row["apiKey"],ids[0])
    def test_no_renew(self):
        with patch.object(m,"visit",return_value="topup") as visit:
            m.topup_hint()
            m.topup_hint()
            visit.assert_called_once_with("topup")
    def test_insufficient_payload(self):
        for info in [{"error":{"message":"请先充值"}},{"error":{"type":"insufficient_quota"}},{"code":402},{"message":"未充值"}]:
            self.assertTrue(m.quota(info))
        self.assertFalse(m.quota({"choices":[{"message":{"content":"余额不足"}}]}))
    def test_zero_cancel(self):
        with patch.object(m,"visit",return_value="topup"),patch.object(m,"get_response",return_value=io.BytesIO(b'{"balance":0}')):
            self.assertIsNone(m.retry_until_active(lambda:m.candidates(mockkey),lambda _:"Q"))
            self.assertFalse(self.path.exists())
    @patch.object(m,"check_balance",return_value=1)
    def test_account(self,balance):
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

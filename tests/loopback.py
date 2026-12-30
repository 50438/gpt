import tempfile,json,threading,subprocess,sys,os,io,time
from unittest.mock import patch
from pathlib import Path
import urllib.request as http
from email.message import Message
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'aikun666/scripts'))
import setup as m
class Response(io.BytesIO):
 def __init__(self,b,typ):
  super().__init__(b)
  self.headers=Message()
  self.headers['Content-Type']=typ
def respond(node,key,payload,resource=None):
 assert key=="test-personal"
 if node==m.BASE: raise ConnectionRefusedError()
 if json.loads(payload)['stream']:return Response(b'data: {"delta":1}\n\ndata: [DONE]\n\n','text/event-stream')
 return Response(b'{"choices":[{"message":{"content":"OK"}}]}','application/json')
with tempfile.TemporaryDirectory() as tmp,patch.object(Path,'home',return_value=Path(tmp)),patch.object(m,"get_response",side_effect=respond):
 mid=m.GROUPS["GPT"][0]
 token=m.save_relay_key("test-personal",[mid])
 t=threading.Thread(target=m.serve,daemon=True)
 t.start()
 time.sleep(.2)
 for mode in (False,True):
  req=http.Request(m.RELAY_URL,data=json.dumps({"model":mid,"stream":mode}).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+token})
  with http.build_opener(http.ProxyHandler({})).open(req,timeout=3) as response:
   data=response.read()
   assert (b'[DONE]' if mode else b'OK') in data
   print('mock fallback via loopback HTTP stream',mode, 'passed')

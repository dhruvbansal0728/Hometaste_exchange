"""Exercise the real routing, validation, role and ownership dependencies over loopback."""
import http.client
import json
import socket
import threading
import time

import uvicorn
from backend.main import app
from backend.models import User, uid
from backend.db import save
from .test_checkout import Flow


class API(Flow):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sock = socket.socket()
        cls.sock.bind(("127.0.0.1",0))
        cls.server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning", access_log=False))
        cls.thread = threading.Thread(target=cls.server.run,kwargs={"sockets":[cls.sock]},daemon=True)
        cls.thread.start()
        while not cls.server.started:
            if not cls.thread.is_alive():
                raise RuntimeError("Test server failed")
            time.sleep(.02)

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(5)
        cls.sock.close()
        super().tearDownClass()

    def request(self, actor, path, body=None, status=200, token=None):
        conn = http.client.HTTPConnection(*self.sock.getsockname(),timeout=5)
        headers = {"Content-Type":"application/json"}
        if actor:
            headers["X-Demo-User"]=actor.id
        if token:
            headers["Idempotency-Key"]=token
        try:
            conn.request("GET" if body is None else "POST","/api/"+path,
                         None if body is None else json.dumps(body),headers)
            response = conn.getresponse()
            raw = response.read()
            self.assertEqual(response.status,status,raw[:200])
            return json.loads(raw)
        finally:
            conn.close()

    def test_guessed_ids_and_role_checks(self):
        oid = self.order()
        other_host = self.call(save,User(role="host",name="Kitchen B"))
        other_source = self.call(save,User(role="source",name="Source B"))
        self.request(None,"workspace",status=422)
        self.request(self.a,"recipes/"+self.live.recipe,status=403)
        self.request(self.ops,"recipes/"+self.live.recipe,status=403)
        self.request(other_host,"recipes/"+self.live.recipe,status=404)
        self.request(other_source,"recipes/"+self.live.recipe,status=404)
        self.request(other_host,"slots/"+self.live.slot,status=404)
        self.request(other_host,"capacity",dict(id=self.live.slot,capacity=2),404)
        self.request(other_source,"suspend",dict(id=self.live.id),404)
        self.request(other_source,"launch",dict(id=self.live.id,action="PAUSED"),404)
        self.request(self.a,"production",dict(id=oid,status="DELIVERED"),403)
        self.request(other_host,"production",dict(id=oid,status="ACKNOWLEDGED"),404)
        for actor in (self.b,other_host):
            self.request(actor,"orders/"+oid,status=404)
            self.assertEqual(self.request(actor,"workspace")["orders"],[])
        self.request(self.host,"reconcile.csv",status=403)
        self.request(self.source,"orders/"+oid,status=403)
        self.request(self.a,"refunds",dict(id=oid,food=1,fee=0,event=uid()),403,"test")
        self.request(self.host,"orders/"+oid)
        self.request(self.host,"production",dict(id=oid,status="DELIVERED"),409)

    def test_lifecycle_and_validation(self):
        l=self.research[0]
        body=dict(id=l.id,active=True)
        first=self.request(self.a,"interest",body)
        self.assertEqual(self.request(self.a,"interest",body)["id"], first["id"])
        self.request(self.a,"interest",dict(id=l.id,active=False))
        self.request(self.a,"quotes",dict(id=l.id),409)
        self.request(self.ops,"launch",dict(id=self.expired.id,action="OPEN"),409)
        q=self.request(self.a,"quotes",dict(id=self.live.id))
        self.request(self.a,"reservations",dict(id=q["id"]),422)
        self.request(self.b,"reservations",dict(id=q["id"]),404,"a")
        h=self.request(self.a,"reservations",dict(id=q["id"]),token="a")
        self.request(self.a,"reservations",dict(id=uid()),409,"a")
        self.request(self.a,"orders",dict(id=h["id"],outcome="SUCCESS",rate=0),422,"a")
        oid=self.request(self.a,"orders",dict(id=h["id"],outcome="SUCCESS"),token="a")["id"]
        for status in ("ACKNOWLEDGED","READY","DELIVERED"):
            self.request(self.host,"production",dict(id=oid,status=status))
        self.request(self.a,"orders/"+oid+"/cancel",{},409)
        scores=dict(taste=5,portion=4,value=4,packaging=3,fulfilment=5)
        self.request(self.a,"orders/"+oid+"/feedback",{**scores,"taste":6},422)
        self.request(self.a,"orders/"+oid+"/feedback",scores)
        self.request(self.a,"orders/"+oid+"/support",{"message":"Missed utensils"})
        desk=self.request(self.ops,"workspace")
        self.assertEqual(desk["orders"][0]["feedback"],[scores])
        self.assertEqual(desk["orders"][0]["tickets"][0]["message"],"Missed utensils")
        self.assertIn("entries",{a["entity"] for a in desk["audit"]})

    def test_cost_approval_and_recipe_versions(self):
        recipes=self.request(self.source,"workspace")["recipes"]
        r=next(x for x in recipes if x["status"]=="PENDING")
        self.request(self.source,"decision",dict(id=r["id"],status="APPROVED"))
        self.request(self.source,"assign",dict(id=self.loss.id,recipe=r["id"]))
        self.request(self.host,"cost",dict(id=self.loss.id,ingredients=3000,packaging=800,
                      labour=1500,wastage=400,setup=120000,days=2))
        check=self.request(self.ops,"evaluate",dict(id=self.loss.id))
        self.assertEqual(check["reasons"],[])
        self.request(self.ops,"launch",dict(id=self.loss.id,action="OPEN"))
        self.request(self.host,"recipes/"+r["id"])
        self.request(self.source,"launch",dict(id=self.loss.id,action="PAUSED"))
        self.request(self.ops,"launch",dict(id=self.loss.id,action="CLOSED"))
        self.request(self.ops,"launch",dict(id=self.loss.id,action="OPEN"),409)

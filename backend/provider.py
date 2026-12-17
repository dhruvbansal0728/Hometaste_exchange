"""Consumer discovery only. No generic method or tool is exposed to the UI."""
import base64
import binascii
import hmac
import http.client
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit
from typing import Annotated, Literal

from pydantic import Field

from .access import scoped_launch, parts
from .contracts import Target
from .db import get, require, row, save
from .models import Choice, User, uid

READS = frozenset({"get_addresses","search_restaurants","search_menu","get_restaurant_menu"})
ROUTES = frozenset({"initialize","notifications/initialized","tools/list","tools/call"})


def config():
    values = {}
    if Path(".env").is_file():
        for line in Path(".env").read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip().startswith("SWIGGY_FOOD_"):
                values[name.strip()] = value.strip().strip('"').strip("'")
    return tuple(os.environ.get("SWIGGY_FOOD_"+k,values.get("SWIGGY_FOOD_"+k,""))
                 for k in ("MCP_ENDPOINT","MCP_TOKEN","ADDRESS_ID"))


class Discovery:
    def __init__(self, endpoint, token):
        self.url = urlsplit(endpoint)
        if (self.url.scheme, self.url.hostname, self.url.path.rstrip("/")) != ("https","mcp.swiggy.com","/food"):
            raise ValueError()
        if self.url.port not in (None,443) or self.url.username or self.url.query or self.url.fragment:
            raise ValueError()
        self.headers = {"Accept":"application/json, text/event-stream", "Content-Type":"application/json",
                        "Authorization":"Bearer "+token}
        self.deadline = time.monotonic()+8
        self.tools = {}

    def rpc(self, method, params):
        if method not in ROUTES or (method=="tools/call" and params.get("name") not in READS):
            raise ValueError("Read tools only")
        timeout = self.deadline-time.monotonic()
        if timeout <= 0:
            raise TimeoutError()
        body = dict(jsonrpc="2.0",method=method,params=params)
        if method != "notifications/initialized":
            body["id"] = uid()
        conn = http.client.HTTPSConnection(self.url.hostname,timeout=timeout)
        try:
            conn.request("POST",self.url.path,body=json.dumps(body),headers=self.headers)
            response = conn.getresponse()
            if response.status not in (200,202):
                raise ValueError()
            if session := response.getheader("Mcp-Session-Id"):
                self.headers["Mcp-Session-Id"] = session
            if "id" not in body:
                return {}
            if "text/event-stream" in response.getheader("Content-Type",""):
                for _ in range(100):
                    if time.monotonic() >= self.deadline:
                        raise TimeoutError()
                    line = response.readline(2_000_000)
                    if not line:
                        raise ValueError()
                    if line.startswith(b"data:"):
                        message = json.loads(line[5:])
                        if message.get("id")==body["id"]:
                            break
            else:
                message = json.loads(response.read(2_000_000))
            if message["id"] != body["id"] or "error" in message:
                raise ValueError()
            return message["result"]
        finally:
            conn.close()

    def discover(self):
        result = self.rpc("initialize", {"protocolVersion":"2025-03-26","capabilities":{},
                          "clientInfo":{"name":"HomeTaste","version":"1.0"}})
        self.headers["MCP-Protocol-Version"] = result["protocolVersion"]
        self.rpc("notifications/initialized",{})
        args = {}
        for _ in range(5):
            page = self.rpc("tools/list",args)
            self.tools.update({t["name"]:t["inputSchema"] for t in page["tools"] if t["name"] in READS})
            if not page.get("nextCursor"):
                break
            args = {"cursor":page["nextCursor"]}
        if set(self.tools)!=READS:
            raise ValueError()

    def read(self, name, **context):
        if name not in READS:
            raise ValueError("Read tools only")
        schema = self.tools[name]
        args = {}
        for key, field in schema.get("properties",{}).items():
            simple = key.lower().replace("_","")
            alias = {"searchquery":"query","searchterm":"query","keyword":"query","term":"query",
                     "addressid":"address","restaurantid":"restaurant","lat":"latitude",
                     "lng":"longitude","lon":"longitude","dishname":"query"}.get(simple,simple)
            value = context.get(alias)
            if value is not None:
                if field.get("type")=="integer":
                    value = int(value)
                elif field.get("type")=="string":
                    value = str(value)
                args[key] = value
            elif key in schema.get("required",[]):
                if "default" not in field:
                    raise ValueError()
                args[key] = field["default"]
        result = self.rpc("tools/call",{"name":name,"arguments":args})
        if result.get("isError"):
            raise ValueError()
        if result.get("structuredContent"):
            return result["structuredContent"]
        return [json.loads(c["text"]) for c in result["content"] if c["type"]=="text"]


def objects(value):
    if isinstance(value,dict):
        yield value
        for v in value.values():
            yield from objects(v)
    elif isinstance(value,list):
        for v in value:
            yield from objects(v)


def items(data, restaurant):
    for obj in objects(data):
        name = obj.get("dishName") or obj.get("name") or obj.get("item_name")
        price = obj.get("priceInPaise",obj.get("price_paise",obj.get("price",obj.get("defaultPrice"))))
        if not isinstance(name,str) or not isinstance(price,(float,int)) or price <= 0:
            continue
        place = obj.get("restaurantName") or obj.get("restaurant_name") or restaurant
        if not isinstance(place,str):
            continue
        # Explicit minor-unit fields and Swiggy menu integer prices use paise.
        if not ("priceInPaise" in obj or "price_paise" in obj) and price<1000:
            price *= 100
        yield dict(name=name[:100], restaurant=place[:100], price=round(price),origin="LIVE")


def alternatives(dish):
    endpoint, token, preferred = config()
    if not endpoint or not token:
        raise PermissionError()
    client = Discovery(endpoint,token)
    client.discover()
    addresses = client.read("get_addresses")
    address = next(a for a in objects(addresses)
        if (identifier:=a.get("addressId",a.get("address_id",a.get("id")))) is not None
        and (not preferred or str(identifier)==preferred))
    query = dish.name.split()[-1]
    args = dict(address=identifier,query=query,latitude=address.get("latitude",address.get("lat")),
                longitude=address.get("longitude",address.get("lng")))
    restaurants = client.read("search_restaurants",**args)
    first = next(x for x in objects(restaurants) if x.get("name") and (x.get("id") or x.get("restaurantId")))
    search = client.read("search_menu",**args)
    menu = client.read("get_restaurant_menu",restaurant=first.get("restaurantId",first.get("id")),**args)
    local = list(items(menu,first["name"]))
    regional = list(items(search,"Swiggy Food"))
    a = next((x for x in local if query.lower() in x["name"].lower()),local[0])
    b = next(x for x in regional if x["name"]!=a["name"] and query.lower() in x["name"].lower())
    return [a,b]


def fixtures(art):
    a,b = ("Chicken pulao","Dum biryani") if art=="biryani" else ("Veg wrap","Paneer roll")
    return [dict(origin="FIXTURE",name=a,restaurant="Campus Canteen",price=9500),
            dict(origin="FIXTURE",name=b,restaurant="Spice Lane",price=11000)]


def fetch(dish):
    try:
        return alternatives(dish), "Swiggy Food MCP", "Live discovery"
    except PermissionError:
        reason = "Missing endpoint or auth"
    except TimeoutError:
        reason = "Discovery timed out"
    except Exception:
        reason = "Provider unavailable or unsupported response"
    return fixtures(dish.art), "Fixture data", reason


# Signed snapshots can be read by any instance while protecting the displayed prices.
_local_key = secrets.token_bytes(32)


def signature(payload):
    password = os.environ.get("HT_DEMO_PASSWORD")
    key = password.encode() if password else _local_key
    return hmac.digest(key, b"comparison:" + payload, "sha256")


def comparison_token(user_id, launch_id, options):
    payload = json.dumps([int(time.time())+300, user_id, launch_id, options],
                         separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(signature(payload) + payload).decode("ascii")


def token_snapshot(token):
    try:
        signed = base64.b64decode(token, altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        return None
    provided, payload = signed[:32], signed[32:]
    if hmac.compare_digest(provided, signature(payload)):
        return json.loads(payload)
    return None


def compare(db, user, key):
    launch = scoped_launch(db,user,key)
    dish, _ = parts(db,launch)
    require(launch.status=="OPEN" and launch.fee is not None and launch.tax is not None, "NOT_AVAILABLE")
    source = get(db, User, dish.source).name
    db.commit()  # Release SQLite's read lock before waiting for the provider.
    options, provider, status = fetch(dish)
    options.append(dict(name=dish.name,restaurant=source,price=launch.food+launch.fee+launch.tax,
                        origin="SIMULATED"))
    for item, code, label in zip(options,"ABC",["Local substitute","Generic regional","Source-approved"]):
        item.update(key=code,kind=label)
    token = comparison_token(user.id, launch.id, options)
    return dict(options=options,token=token,provider=provider,status=status)


class Selection(Target):
    token: Annotated[str, Field(min_length=1, max_length=4096)]
    option: Literal["A","B","C","NONE"]


def choose(db,user,body):
    launch = scoped_launch(db,user,body.id)
    data = token_snapshot(body.token)
    require(data and data[0]>time.time() and data[1:3]==[user.id,launch.id],"COMPARISON_EXPIRED")
    return row(save(db,Choice(student=user.id,launch=launch.id,alternatives=data[3],option=body.option)))

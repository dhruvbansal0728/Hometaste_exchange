import unittest
from unittest.mock import patch
from backend.provider import Discovery, fetch, READS
from backend.models import Dish
from .test_checkout import Flow


class Boundary(Flow):
    @patch("http.client.HTTPSConnection",side_effect=AssertionError("network"))
    @patch("socket.socket.connect",side_effect=AssertionError("network"))
    def test_simulation_is_offline(self, connect, https):
        for outcome in ("SUCCESS","DELAYED","UNKNOWN","FAILURE"):
            self.order(outcome)
        https.assert_not_called()
        connect.assert_not_called()

    def test_deny_non_reads(self):
        self.assertEqual(READS,{"get_addresses","search_restaurants","search_menu","get_restaurant_menu"})
        client = Discovery("https://mcp.swiggy.com/food","dummy")
        for name in ("cart","place_order","payment","checkout","add_to_cart"):
            with self.assertRaises(ValueError):
                client.read(name)
            with self.assertRaises(ValueError):
                client.rpc("tools/call",{"name":name})

    @patch("backend.provider.config",return_value=("https://mcp.swiggy.com/food","dummy",""))
    def test_discovery_and_timeout(self,_):
        calls=[]
        def rpc(method,params):
            if method=="initialize":
                return {"protocolVersion":"2025-03-26"}
            if method=="tools/list":
                return {"tools":[{"name":n,"inputSchema":{"properties":{"addressId":{"type":"string"}}}}
                                 for n in READS|{"place_order"}]}
            if method=="tools/call":
                calls.append(params["name"])
                return {"structuredContent":[[{"id":"a"}],[{"id":1,"name":"Nearby"}],
                    [{"name":"Veg Biryani","price":130}],[{"name":"Egg Biryani","price":12500}]][len(calls)-1]}
        dish=Dish(name="Dum Biryani",art="biryani")
        with patch.object(Discovery,"rpc",side_effect=rpc):
            result=fetch(dish)
            self.assertEqual([i["price"] for i in result[0]],[12500,13000])
            self.assertEqual(set(calls),READS)
        with patch.object(Discovery,"rpc",side_effect=TimeoutError):
            self.assertEqual(fetch(dish)[0][0]["origin"],"FIXTURE")
        with patch("backend.provider.config",return_value=("","","")):
            self.assertIn("Missing",fetch(dish)[2])

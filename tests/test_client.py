import json
import unittest

from jobboard.client import MetixClient, MetixError


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        status, body, headers = self.responses.pop(0)
        return status, headers, json.dumps(body).encode()


def ok(data):
    return 200, {"code": 200, "msg": "ok", "data": data}, {}


def make(responses, **kwargs):
    transport = FakeTransport(responses)
    naps = []
    client = MetixClient("metix_test", transport=transport, sleep=naps.append, **kwargs)
    return client, transport, naps


class ClientTest(unittest.TestCase):
    def test_requires_a_key_and_https(self):
        with self.assertRaises(MetixError):
            MetixClient("")
        with self.assertRaises(MetixError):
            MetixClient("k", "http://insecure.example")

    def test_query_sends_the_tree_and_counts_credits(self):
        client, transport, _ = make([ok({"job_ids": ["a"] * 26, "total": 300, "next": "cur"})])
        where = {"all": [{"field": "title", "match": "remote"}]}
        page = client.query_jobs(where, 40, after="prev")
        request = transport.requests[0]
        self.assertEqual(request.full_url, "https://mira-api.metix.ai/v1/jobs/query")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer metix_test")
        self.assertEqual(json.loads(request.data), {"where": where, "size": 40, "after": "prev"})
        self.assertEqual((len(page.ids), page.total, page.next), (26, 300, "cur"))
        self.assertEqual(client.credits, 2)

    def test_last_page_has_no_cursor(self):
        client, _, _ = make([ok({"job_ids": [], "total": 0})])
        page = client.query_jobs({"all": []}, 10)
        self.assertEqual((page.ids, page.next), ((), None))
        self.assertEqual(client.credits, 0)

    def test_details_are_batched_by_one_hundred(self):
        ids = [f"id{i}" for i in range(130)]
        client, transport, _ = make(
            [
                ok({"results": [{"id": i} for i in ids[:100]], "not_found": []}),
                ok({"results": [{"id": i} for i in ids[100:128]], "not_found": ids[128:]}),
            ]
        )
        records = client.get_jobs(ids)
        self.assertEqual(len(records), 128)
        self.assertEqual(
            [len(json.loads(r.data)["job_ids"]) for r in transport.requests], [100, 30]
        )
        self.assertNotIn("description", json.loads(transport.requests[0].data)["_source"])
        self.assertEqual(client.credits, 20 + 6)

    def test_retries_after_rate_limit(self):
        client, transport, naps = make(
            [
                (429, {"code": 429, "msg": "slow down"}, {"Retry-After": "3"}),
                ok({"active": True}),
            ]
        )
        self.assertEqual(client.key_status(), {"active": True})
        self.assertEqual(naps, [3.0])
        self.assertEqual(len(transport.requests), 2)

    def test_gives_up_on_repeated_server_errors(self):
        client, transport, naps = make([(503, {}, {})] * 3, retries=2)
        with self.assertRaises(MetixError) as caught:
            client.key_status()
        self.assertEqual(caught.exception.status, 503)
        self.assertEqual(len(transport.requests), 3)
        self.assertEqual(len(naps), 2)

    def test_client_errors_are_not_retried_and_never_show_the_key(self):
        client, transport, _ = make(
            [
                (
                    402,
                    {"code": 402, "msg": "Insufficient quota", "error_code": "insufficient_quota"},
                    {},
                ),
            ]
        )
        with self.assertRaises(MetixError) as caught:
            client.query_jobs({"all": []}, 10)
        self.assertEqual(caught.exception.error_code, "insufficient_quota")
        self.assertEqual(len(transport.requests), 1)
        self.assertNotIn("metix_test", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

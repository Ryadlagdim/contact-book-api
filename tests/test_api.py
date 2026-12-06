import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import create_app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = create_app(os.path.join(self.tmp.name, "t.db")).test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, name="Ada Lovelace", email="ada@example.com", **extra):
        return self.c.post("/contacts", json={"name": name, "email": email, **extra})

    def test_crud_flow(self):
        r = self.add(phone="+212 600-000000", tags=["Work", "math"])
        self.assertEqual(r.status_code, 201)
        body = r.get_json()["data"]
        self.assertEqual(body["tags"], ["work", "math"])
        cid = body["id"]
        self.assertEqual(self.c.get(f"/contacts/{cid}").get_json()["data"]["email"], "ada@example.com")
        r = self.c.patch(f"/contacts/{cid}", json={"name": "Ada King"})
        self.assertEqual(r.get_json()["data"]["name"], "Ada King")
        self.assertEqual(self.c.delete(f"/contacts/{cid}").status_code, 204)
        self.assertEqual(self.c.get(f"/contacts/{cid}").status_code, 404)

    def test_validation_errors(self):
        r = self.c.post("/contacts", json={"name": "", "email": "nope", "phone": "abc", "tags": "x"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(set(r.get_json()["details"]), {"name", "email", "phone", "tags"})

    def test_bad_json_and_wrong_types(self):
        self.assertEqual(self.c.post("/contacts", data="not json", content_type="application/json").status_code, 400)
        self.assertEqual(self.c.post("/contacts", json=[1, 2]).status_code, 400)

    def test_duplicate_email_conflict(self):
        self.add()
        self.assertEqual(self.add(name="Other").status_code, 409)

    def test_search_filter_and_pagination(self):
        for i in range(5):
            self.add(name=f"Person {i}", email=f"p{i}@example.com", tags=["team"] if i % 2 == 0 else [])
        self.add(name="100% Real_Name", email="real@example.com")
        data = self.c.get("/contacts?per_page=2&page=2").get_json()
        self.assertEqual((data["total"], len(data["data"]), data["page"]), (6, 2, 2))
        self.assertEqual(self.c.get("/contacts?tag=team").get_json()["total"], 3)
        self.assertEqual(self.c.get("/contacts?q=Person 3").get_json()["total"], 1)
        self.assertEqual(self.c.get("/contacts?q=%25").get_json()["total"], 1)  # wildcard is escaped

    def test_sql_injection_attempt_is_harmless(self):
        self.add()
        r = self.c.get("/contacts?q=' OR 1=1 --")
        self.assertEqual(r.get_json()["total"], 0)
        self.assertEqual(self.c.get("/contacts").get_json()["total"], 1)

    def test_error_responses_are_json(self):
        self.assertEqual(self.c.get("/nope").get_json(), {"error": "Not found."})
        self.assertEqual(self.c.put("/contacts").status_code, 405)
        self.assertEqual(self.c.get("/contacts?page=abc").status_code, 400)

    def test_patch_cannot_change_unknown_fields(self):
        cid = self.add().get_json()["data"]["id"]
        self.c.patch(f"/contacts/{cid}", json={"id": 99, "created_at": "x", "name": "N"})
        data = self.c.get(f"/contacts/{cid}").get_json()["data"]
        self.assertEqual((data["id"], data["name"]), (cid, "N"))
        self.assertEqual(self.c.patch(f"/contacts/{cid}", json={}).status_code, 400)

    def test_large_body_rejected(self):
        self.assertEqual(self.c.post("/contacts", json={"name": "x" * 70000, "email": "a@b.co"}).status_code, 413)


if __name__ == "__main__":
    unittest.main(verbosity=1)

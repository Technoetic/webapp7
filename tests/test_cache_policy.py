"""Cache preflight contracts. Every request is a fixture or an ephemeral loopback GET."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from cachekit import demo
from cachekit.pin import pin
from cachekit.policy import (
    Blocked, Response, audit, check_asset, check_document, fetch, fresh, json_object, pair,
    read_plan, sha, validate,
)
from cachekit.rehearsal import MISSING, serve


class Preflight(unittest.TestCase):
    def setUp(self):
        self.a, self.left = demo.preview("A", True)
        self.b, self.right = demo.preview("B", True)
        self.a["origin"] = "https://a.example.invalid"
        self.b["origin"] = "https://b.example.invalid"
        self.right.update({p: self.left[p] for p in self.a["assets"]})
        self.calls = []

    def get(self, origin, path, validator=None):
        self.calls.append((origin, path, validator))
        return (self.left if origin == self.a["origin"] else self.right).get(path, MISSING)

    def test_real_http_read_and_conditional_revalidation(self):
        a, b = pair(self.a, self.b, self.get)
        self.assertTrue(set(self.a["assets"]) <= b.keys())
        checks = {p: value for _, p, value in self.calls if value}
        self.assertEqual(checks, {p: a[p].headers["etag"] for p in ("/", "/orders", "/sw.js")})
        with serve(lambda p: self.left.get(p, MISSING)) as (origin, _):
            self.assertEqual(fetch(origin, "/", checks["/"]).body, a["/"].body)
            self.assertEqual(fetch(origin, "/unavailable").status, 404)

    def test_invalid_scope_is_rejected_before_any_fetch(self):
        for change in (dict(schema=True), dict(schema=2), dict(draft=1), dict(api={}),
                       dict(entry="../"), dict(target="//elsewhere"), dict(version="/orders"),
                       dict(entry="/a%2fb"), dict(entry="/#test"), dict(entry="/a/../b"),
                       dict(assets=[]), dict(storage=["both"]), dict(storage=["indexedDB"] * 2),
                       dict(build=""), dict(worker={"path": "/hello.js"}), dict(extra=1)):
            with self.subTest(keys=list(change)), self.assertRaises(Blocked):
                pair(self.a, {**self.b, **change}, self.get)
        self.assertFalse(self.calls)

    def test_origins_and_paths_cannot_supply_credentials_or_redirects(self):
        for field in ["http://a.example.invalid", "https://example.invalid:70000", "https://test/path",
                      "https://a.example.invalid?x", "https://bad" + "@" + "test.invalid",
                      "http://127.0.0.1:0", "http://localhost:88/"]:
            with self.subTest(origin=field), self.assertRaises(Blocked):
                validate(dict(self.a, origin=field))
        self.assertIsNotNone(validate(dict(self.a, origin="http://localhost:88", entry="/?page=2")))
        with self.assertRaisesRegex(Blocked, "unexpected_status"):
            audit(self.a, lambda *_: Response(302, {"location": self.b["origin"]}, b""))

    def test_ambiguous_json_is_rejected(self):
        for raw in [b'{"k":1,"k":2}', b'{"a":{"k":1,"k":2}}', b'{"x":NaN}', b"[]", b"x", b"\xff"]:
            with self.subTest(raw=raw), self.assertRaises(Blocked):
                json_object(raw)

    def test_revalidation_or_no_store_is_mandatory(self):
        for policy in ["public", "no-cache=foo", "no-cache, immutable", "max-age=0", "no-cache, max-age=1",
                       "no-cache, stale-if-error=8", "no-store, public", "no-store, no-store", "no-store=1"]:
            with self.subTest(cc=policy), self.assertRaises(Blocked):
                fresh({"cache-control": policy, "etag": '"v"'})
        for api, headers in [(True, {"etag": '"v"'}), (False, {}), (False, {"etag": "unquoted"})]:
            with self.assertRaises(Blocked):
                fresh({"cache-control": "no-cache", **headers}, api=api)
        fresh({"cache-control": "no-cache", "etag": 'W/"v"'})
        fresh({"cache-control": "private, no-store"}, api=True)

    def test_edge_and_sensitive_conflicts_block(self):
        for headers in [{"age": "120"}, {"cf-cache-status": "HIT"}, {"x-cache": "Hit from edge"},
                        {"cache-status": "edge; hit; ttl=20"}, {"cdn-cache-control": "no-cache"},
                        {"cloudflare-cdn-cache-control": "max-age=60"}, {"surrogate-control": "s-maxage=120"},
                        {"cdn-cache-control": "no-store, stale-while-revalidate=15"}]:
            with self.subTest(headers=headers), self.assertRaises(Blocked):
                fresh({"cache-control": "private, no-store", **headers}, api=True)

    def test_document_and_assets_are_pinned_to_the_plan(self):
        orig = self.left["/"]
        for old, new in [(b'content="A"', b'content="B"'), (b"<head>", b'<head><base href="/">'),
                         (b"/assets/A/", b"/assets/B/"), (b"app.mjs", b"screen.css"),
                         (b"app.mjs", b"app.mjs?cache=1"), (b"/assets/A/", b"//cdn.invalid/"),
                         (b"<head>", b'<head><link rel="preload" as="style" href="/old.css">'),
                         (b"<head>", b'<head><meta name="webapp-build" content="A">')]:
            with self.subTest(ref=new), self.assertRaises(Blocked):
                check_document(replace(orig, body=orig.body.replace(old, new)), "/", self.a)
        with self.assertRaisesRegex(Blocked, "html_mime"):
            check_document(demo.reply("{}"), "/", self.a)
        with self.assertRaisesRegex(Blocked, "asset_mime"):
            check_asset(orig, "/app.js", sha(orig.body))

    def test_asset_policy_and_digest_are_independent(self):
        path = "/assets/A/app.mjs"
        js = self.left[path]
        bad = replace(js, body=js.body + b" ")
        with self.assertRaisesRegex(Blocked, "asset_digest_mismatch"):
            check_asset(bad, path, sha(js.body))
        for cc in ["", "immutable, no-store", "max-age=12,public,private", "max-age=20, immutable",
                   "public, immutable, max-age=0", "public, max-age=1"]:
            with self.subTest(cc=cc), self.assertRaises(Blocked):
                check_asset(replace(js, headers={**js.headers, "cache-control": cc}), path,
                            sha(js.body), precache=True)
        check_asset(demo.reply("ok", "text/javascript"), path, sha(b"ok"))

    def test_release_id_or_actual_digest_is_required_in_asset_path(self):
        digest = sha(b"ok")
        validate(dict(self.a, assets={"/js/app." + digest[:8] + ".js": digest}))
        for path in ["/js/app.js", "/app.01234567.js", "/js/app.B.js", "/js/app?b=A", "/A/private.txt"]:
            with self.subTest(path=path), self.assertRaises(Blocked):
                validate(dict(self.a, assets={path: digest}))

    def test_api_worker_and_version_must_match_independently(self):
        for path, reason in [("/api/status", "api_version_mismatch"), ("/version.json", "version_mismatch"),
                             ("/sw.js", "asset_digest_mismatch"), ("/orders", "html_build_mismatch")]:
            with self.subTest(path=path), self.assertRaisesRegex(Blocked, reason):
                audit(self.b, lambda origin, p: self.left[p] if p == path else self.right[p])

    def test_missing_previous_asset_is_not_masked_by_a_shell(self):
        path = next(iter(self.a["assets"]))
        for response, code in [(MISSING, "previous_asset_missing"), (self.left["/"], "asset_mime"),
                               (self.right["/assets/B/app.mjs"], "asset_digest_mismatch")]:
            self.right[path] = response
            with self.subTest(expected=code), self.assertRaisesRegex(Blocked, code):
                pair(self.a, self.b, self.get)

    def test_weak_reused_validator_and_incorrect_304_block(self):
        def stale(origin, path, validator=None):
            if validator:
                return Response(304, {}, b"")
            return self.get(origin, path)

        with self.assertRaisesRegex(Blocked, "old_validator_response"):
            pair(self.a, self.b, stale)
        self.right["/"].headers["etag"] = "W/" + self.left["/"].headers["etag"]
        with self.assertRaisesRegex(Blocked, "reused_validator"):
            pair(self.a, self.b, self.get)

    def test_different_builds_cannot_rewrite_an_immutable_path(self):
        path = "/assets/A/vendor.B.js"
        for plan, files in [(self.a, self.left), (self.b, self.right)]:
            files[path] = demo.reply(plan["build"], "text/javascript", demo.PUBLIC)
            plan["assets"][path] = sha(files[path].body)
        with self.assertRaisesRegex(Blocked, "reused_asset_url"):
            pair(self.a, self.b, self.get)

    def test_no_silent_scope_downgrade(self):
        for changed in [dict(api=None), dict(draft=False), dict(worker=None), dict(storage=[]),
                        dict(worker={**self.b["worker"], "cachePrefix": "other"}), dict(entry="/app")]:
            with self.assertRaises(Blocked):
                pair(self.a, {**self.b, **changed}, self.get)
        with self.assertRaisesRegex(Blocked, "same_build"):
            pair(self.a, self.a, self.get)
        self.assertFalse(self.calls)


class BuildPlan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "preview.source.json"
        self.out = self.root / "preview.json"
        self.plan, files = demo.preview("A", True)
        self.plan["origin"] = "https://preview.example.invalid"
        self.template = dict(self.plan, assets=list(self.plan["assets"]),
                             worker={"path": "/sw.js", "cachePrefix": "demo"})
        for name in [*self.template["assets"], "/sw.js"]:
            file = self.root / name[1:]
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(files[name].body)

    def build(self):
        self.source.write_text(json.dumps(self.template), encoding="utf-8")
        return pin(self.source, self.root, self.out)

    def test_hashes_local_files_only_and_never_replaces_a_plan(self):
        self.assertEqual(self.build(), self.plan)
        self.assertEqual(read_plan(self.out), self.plan)
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual(read_plan(self.out), self.plan)

    def test_duplicate_traversal_and_missing_assets_leave_no_plan(self):
        for asset in ["/assets/A/app.mjs", "/../A/file.js", "/A/missing.js", "https://test.invalid/A/app.js"]:
            self.template["assets"].append(asset)
            with self.assertRaises((Blocked, OSError)):
                self.build()
            self.template["assets"].pop()
            self.assertFalse(self.out.exists())

    def test_linked_assets_are_refused(self):
        duplicate = self.root / "A.js"
        try:
            duplicate.hardlink_to(self.root / "assets/A/app.mjs")
        except OSError:
            self.skipTest("Hardlinks unavailable")
        with self.assertRaisesRegex(Blocked, "invalid_input_file"):
            self.build()
        self.assertFalse(self.out.exists())

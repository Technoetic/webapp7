"""Plans, headers and bytes: what the HTTP part of the gate accepts and what it stops, with the exact reason."""
import contextlib
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import itertools
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cachekit import demo
from cachekit.pin import pin
from cachekit.policy import (
    MAX_FILE, Blocked, Response, audit, check_asset, check_document, compare, documents, fetch, fresh, json_object,
    read_plan, references, revalidated, sha, valid_path, validate, versioned,
)
from cachekit.rehearsal import MISSING

A, B, BACK = "https://a.example.invalid", "https://b.example.invalid", "https://back.example.invalid"
IMMUTABLE = "public, max-age=31536000, immutable"


class Case(unittest.TestCase):
    def blocked(self, code, run, *args, at=None, side=None, fields=None, **options):
        with self.assertRaises(Blocked) as caught:
            run(*args, **options)
        self.assertEqual(caught.exception.code, code)
        if at:
            self.assertEqual(caught.exception.path, at)
        if side:
            self.assertEqual(caught.exception.side, side)
        if fields:
            self.assertEqual(caught.exception.details, {"fields": fields})


class Plans(Case):
    def setUp(self):
        self.plan = {**demo.preview("A", True)[0], "origin": A}

    def test_left_out_fields_are_filled_in(self):
        short = {key: self.plan[key] for key in ("schema", "origin", "build", "entry", "target", "version", "assets")}
        self.assertEqual(validate(short), {**short, "live": [], "draft": None, "save": None, "worker": None, "storage": []})
        self.assertEqual(documents(validate(short)), ["/", "/orders"])
        self.assertEqual(documents({**validate(short), "draft": {"page": "/note", "field": "input"}}), ["/", "/orders", "/note"])

    def test_every_field_is_checked(self):
        digest = "0" * 64
        worker = self.plan["worker"]
        for change, code in [
            ({"schema": 1}, "unsupported_plan"), ({"schema": True}, "unsupported_plan"), ({"extra": 1}, "invalid_plan_fields"),
            ({"build": ""}, "invalid_build"), ({"build": "a b"}, "invalid_build"), ({"build": "x" * 97}, "invalid_build"),
            ({"entry": "../"}, "invalid_path"), ({"target": "//elsewhere"}, "invalid_path"), ({"entry": "/#x"}, "invalid_path"),
            ({"version": "version.json"}, "invalid_version"), ({"version": {"path": "/v.json"}}, "invalid_version"),
            ({"version": {"path": "/v.json", "key": ""}}, "invalid_version"), ({"version": "/orders"}, "duplicate_path"),
            ({"target": "/"}, "duplicate_path"), ({"assets": {}}, "invalid_asset_count"), ({"assets": []}, "invalid_asset_count"),
            ({"assets": {f"/{i}.js": digest for i in range(1001)}}, "invalid_asset_count"),
            ({"assets": {"/a.png": digest}}, "invalid_asset"), ({"assets": {"/a.js": "0" * 63}}, "invalid_asset"),
            ({"assets": {"/a.js?x": digest}}, "invalid_asset"), ({"live": "/api/"}, "invalid_live"), ({"live": ["/"]}, "invalid_live"),
            ({"live": ["/x/"] * 21}, "invalid_live"), ({"live": ["/ord"]}, "live_covers_checked_path"),
            ({"live": ["/version"]}, "live_covers_checked_path"), ({"live": ["/assets/"]}, "live_covers_checked_path"),
            ({"draft": True}, "invalid_draft"), ({"draft": {"page": "/", "field": ""}}, "invalid_draft"),
            ({"draft": {"page": "x", "field": "input"}}, "invalid_draft"), ({"draft": None}, "invalid_save"),
            ({"save": {**self.plan["save"], "answer": "ok"}}, "invalid_save"), ({"save": {**self.plan["save"], "button": "\n"}}, "invalid_save"),
            ({"save": {**self.plan["save"], "request": "//x"}}, "invalid_save"), ({"save": {"button": "button"}}, "invalid_save"),
            ({"worker": {**worker, "path": "/sw.mjs"}}, "invalid_worker"), ({"worker": {**worker, "sha256": ""}}, "invalid_worker"),
            ({"worker": {**worker, "cachePrefix": "a b"}}, "invalid_worker"), ({"worker": {"path": "/sw.js"}}, "invalid_worker"),
            ({"storage": ["both"]}, "invalid_storage"), ({"storage": ["indexedDB"] * 2}, "invalid_storage"), ({"storage": None}, "invalid_storage"),
        ]:
            with self.subTest(change=change):
                self.blocked(code, validate, {**self.plan, **change})
        for field in ("schema", "origin", "build", "entry", "target", "version", "assets"):
            with self.subTest(missing=field):
                self.blocked("unsupported_plan" if field == "schema" else "invalid_plan_fields", validate,
                             {key: value for key, value in self.plan.items() if key != field})
        self.blocked("invalid_plan_fields", validate, [])

    def test_wrong_fields_are_named(self):
        """All at once, the missing ones first. The names come from a file of the user, so there is a limit."""
        plan = {key: value for key, value in self.plan.items() if key not in ("target", "entry")}
        self.blocked("invalid_plan_fields", validate, plan, fields=["entry", "target"])
        self.blocked("invalid_plan_fields", validate, {**plan, "api": [], "Entry": "/"}, fields=["entry", "target", "Entry", "api"])
        self.blocked("invalid_plan_fields", validate, {**plan, **{f"{i:02}" + "x" * 99: 1 for i in range(50)}},
                     fields=["entry", "target"] + [f"{i:02}" + "x" * 38 for i in range(8)])

    def test_origins_hold_neither_credentials_nor_paths(self):
        for origin in ["https://a.example.invalid", "https://a.example.invalid:8443", "http://localhost:88", "http://127.0.0.1:5000"]:
            validate({**self.plan, "origin": origin})
        for origin, code in [
            ("http://a.example.invalid", "https_required"), ("http://127.0.0.1.example.invalid", "https_required"),
            ("https://example.invalid:70000", "invalid_origin"), ("http://127.0.0.1:0", "invalid_origin"),
            ("https://example.invalid/", "invalid_origin"), ("https://example.invalid?x", "invalid_origin"),
            ("https://user" + "@" + "example.invalid", "invalid_origin"), ("ftp://example.invalid", "invalid_origin"),
            ("https://example.invalid\n", "invalid_origin"), (None, "invalid_origin"), ("https://" + "a" * 300, "invalid_origin"),
        ]:
            with self.subTest(origin=origin):
                self.blocked(code, validate, {**self.plan, "origin": origin})

    def test_addresses_of_real_frameworks_are_accepted(self):
        for path in ["/", "/a/b", "/_next/static/chunks/app/(shop)/items/[id]/page-0a1b2c3d4e5f6071.js", "/@scope/x.js", "/a%20b.js", "/~me",
                     "/$id", "/a,b+c.js", "/" + "a" * 511]:
            with self.subTest(path=path):
                self.assertTrue(valid_path(path))
        for path in ["", "a", "//x", "/a//b", "/../a", "/a/./b", "/a/..", "/a?b=1", "/a#b", "/a b", "/%zz", "/é", "/a\\b", "/a\n", "/" + "a" * 512, None, 1]:
            with self.subTest(path=path):
                self.assertFalse(valid_path(path))
        for path in ["/?page=2", "/list?q=a%20b&sort=-x", "/a?b"]:
            with self.subTest(path=path):
                self.assertTrue(valid_path(path, query=True))
        for path in ["/?", "/a?b#c", "/a?b=<x>", "/a?%2", "//a?b"]:
            with self.subTest(path=path):
                self.assertFalse(valid_path(path, query=True))

    def test_ambiguous_json_is_refused(self):
        self.assertEqual(json_object(b'\xef\xbb\xbf{"a": {"b": 1}}'), {"a": {"b": 1}})
        for raw, code in [(b'{"k":1,"k":2}', "duplicate_json_key"), (b'{"a":{"k":1,"k":2}}', "duplicate_json_key"),
                          (b'{"x":NaN}', "invalid_json"), (b"[]", "invalid_json"), (b"x", "invalid_json"), (b"\xff", "invalid_json")]:
            with self.subTest(raw=raw):
                self.blocked(code, json_object, raw)

    def test_a_plan_file_has_a_size_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "plan.json"
            self.blocked("invalid_plan_file", read_plan, file)
            file.write_text(json.dumps(self.plan), encoding="utf-8")
            self.assertEqual(read_plan(file), self.plan)
            file.write_text(json.dumps(self.plan) + " " * 512 * 1024, encoding="utf-8")
            self.blocked("invalid_plan_file", read_plan, file)


class Headers(Case):
    def test_pages_are_asked_for_every_time(self):
        for headers in [
            {"cache-control": "no-cache", "etag": 'W/"v"'}, {"cache-control": "No-Cache", "etag": '""'}, {"cache-control": "private, no-store"},
            {"cache-control": "no-cache,no-cache", "etag": '"v"'}, {"cache-control": "no-cache,no-store, no-cache"},  # nginx adds a line of its own
            {"cache-control": "no-store", "age": "0", "cf-cache-status": "BYPASS"},
            # what Vercel, Netlify and Cloudflare send for static files by default
            {"cache-control": "public, max-age=0, must-revalidate", "etag": '"v"'},
            {"cache-control": "public, max-age=0, must-revalidate", "etag": '"v"', "x-cache": "Hit from cdn", "age": "20"},
        ]:
            with self.subTest(headers=headers):
                fresh(headers)
                self.assertTrue(revalidated(headers))

    def test_pages_that_a_browser_or_a_cdn_may_keep_are_stopped(self):
        etag = {"etag": '"v"'}
        for headers, code in [
            ({}, "revalidation_required"), (etag, "revalidation_required"), ({"cache-control": "public", **etag}, "revalidation_required"),
            ({"cache-control": "max-age=0", **etag}, "revalidation_required"), ({"cache-control": "no-cache"}, "revalidation_required"),
            ({"cache-control": "no-cache", "etag": "v"}, "revalidation_required"), ({"cache-control": "max-age=600", **etag}, "positive_cache_lifetime"),
            ({"cache-control": "no-cache, max-age=1", **etag}, "positive_cache_lifetime"), ({"cache-control": "no-cache, s-maxage=9", **etag}, "positive_cache_lifetime"),
            ({"cache-control": "no-cache, immutable", **etag}, "stale_policy"), ({"cache-control": "no-cache, stale-if-error=8", **etag}, "stale_policy"),
            ({"cache-control": "no-cache, stale-while-revalidate=8", **etag}, "stale_policy"),
            ({"cache-control": "no-cache=foo", **etag}, "qualified_cache_directive"), ({"cache-control": "no-store=1"}, "qualified_cache_directive"),
            ({"cache-control": "no-cache, max-age=0, max-age=9", **etag}, "invalid_cache_directives"), ({"cache-control": "no-cache,", **etag}, "invalid_cache_directives"),
            ({"cache-control": "no-cache", "cdn-cache-control": "max-age=60", **etag}, "positive_cache_lifetime"),
            ({"cache-control": "no-cache", "cloudflare-cdn-cache-control": "max-age=60", **etag}, "positive_cache_lifetime"),
            ({"cache-control": "no-cache", "surrogate-control": "s-maxage=120", **etag}, "positive_cache_lifetime"),
            ({"cache-control": "no-store", "cdn-cache-control": "no-store, stale-while-revalidate=15"}, "stale_policy"),
            ({"cache-control": "no-store", "age": "120"}, "cached_no_store"), ({"cache-control": "no-store", "cf-cache-status": "HIT"}, "cached_no_store"),
            ({"cache-control": "no-store", "x-cache": "Hit from cdn"}, "cached_no_store"), ({"cache-control": "no-store", "cache-status": "cdn; hit; ttl=20"}, "cached_no_store"),
        ]:
            with self.subTest(headers=headers):
                self.blocked(code, fresh, headers)

    def test_a_script_needs_a_policy_and_a_name_that_changes(self):
        body = b"export {};"
        digest = sha(body)

        def check(cache="no-store", path="/index-BRBmoGS9.js", mime="text/javascript", data=body, etag=None, **options):
            headers = {"content-type": mime + "; charset=utf-8", "cache-control": cache, **({"etag": etag} if etag else {})}
            check_asset(Response(200, headers, data), path, digest, path in versioned([path], "r17"), **options)

        check(), check(IMMUTABLE), check("max-age=60"), check("no-cache"), check(IMMUTABLE, precache=True)
        check("public, max-age=0, must-revalidate", "/app.js", etag='"v"')  # No hash is needed when the browser asks every time.
        for code, options in [
            ("asset_digest_mismatch", {"data": body + b" "}), ("asset_digest_mismatch", {"data": b""}), ("asset_mime", {"mime": "text/html"}),
            ("asset_mime", {"mime": "text/javascript", "path": "/index-BRBmoGS9.css"}), ("missing_asset_policy", {"cache": ""}),
            ("missing_asset_policy", {"cache": "public"}), ("invalid_asset_lifetime", {"cache": "max-age=soon"}),
            ("conflicting_asset_policy", {"cache": "max-age=12, public, private"}), ("invalid_immutable_policy", {"cache": "max-age=9, immutable, no-store"}),
            ("invalid_immutable_policy", {"cache": "public, max-age=0, immutable"}), ("invalid_immutable_policy", {"cache": "no-cache, immutable, max-age=9"}),
            ("invalid_immutable_policy", {"cache": "public, max-age=9", "precache": True}), ("public_asset_required", {"cache": "max-age=9, immutable", "precache": True}),
            ("unversioned_asset", {"cache": IMMUTABLE, "path": "/app.js"}), ("unversioned_asset", {"cache": "no-cache", "path": "/app.js"}),
            ("unversioned_asset", {"cache": "public, max-age=0, must-revalidate", "path": "/app.js"}),
        ]:
            with self.subTest(code=code, **{k: str(v) for k, v in options.items()}):
                self.blocked(code, check, **options)

    def test_names_that_bundlers_write_count_as_versioned(self):
        for path in [
            "/assets/index-BRBmoGS9.js", "/assets/shared-ChJ_j-JJ.css", "/assets/index-BVtLlm_6.js", "/assets/lazy-DSGgElxY.js",  # Vite
            "/static/js/main.293cee09.js", "/static/js/899.82bcceef.chunk.js", "/main.8e0d62a03aa1f9a2b1c4.js", "/8e0d62a03aa1f9a2b1c4.js",  # webpack
            "/chunk-DEFJT7KY.js", "/main-5CPAKBJA.js",  # esbuild, Angular
            "/index.8e3f1a2b.js",  # Parcel
            "/_next/static/chunks/pages/index-0a1b2c3d4e5f6071.js", "/_next/static/bXa9Q2LkZpW8vTnR4sYuE/_buildManifest.js",  # Next.js
            "/_next/static/HqWZkRfTqmQd-LrBvUXyN/_buildManifest.js", "/shop/_next/static/HqWZkRfTqmQd-LrBvUXyN/_buildManifest.js",  # about 3 of 100 IDs have no digit
            "/files/bXa9Q2LkZpW8vTnR4sYuE/app.js",
            "/_next/static/immutable/chunks/0m8-uuq4tihvy.js", "/assets/8c46d116bc79/main.js",  # the starter app
            "/r17/app.js", "/app.r17.js", "/r17-app.js",
        ]:
            with self.subTest(path=path):
                self.assertEqual(versioned([path], "r17"), {path})
        for path in ["/app.js", "/main.js", "/index.mjs", "/js/jquery-3.7.1.min.js", "/js/vendor-prefixed.js", "/service-worker.js", "/css/theme.dark.css",
                     "/r171/app.js", "/a/bootstrap.bundle.js", "/cardComponent.js", "/js/polyfills.js", "/internationalization.js", "/Ab3/app.js",
                     "/InventoryManagement/vendor.js", "/EnterpriseApplication/vendor.js", "/_content/MyRazorClassLibrary/app.js", "/_next/static/InventoryManagement/app.js"]:
            with self.subTest(path=path):
                self.assertEqual(versioned([path], "r17"), set())

    def test_a_hash_that_looks_like_a_word_is_judged_by_its_neighbours(self):
        clear, word = ["/assets/index-BRBmoGS9.js", "/assets/lazy-DSGgEl9Y.js"], "/assets/shared-abcdefgh.js"
        self.assertEqual(versioned([*clear, word], "r17"), {*clear, word})
        self.assertEqual(versioned([*clear, word, "/assets/main.js"], "r17"), {*clear, word})
        self.assertEqual(versioned([clear[0], word, "/assets/main.js"], "r17"), {clear[0]})
        self.assertEqual(versioned([*clear, "/shared-abcdefgh.js"], "r17"), set(clear))
        self.assertEqual(versioned(["/c/0m8-uuq4tihvy.js", "/c/kwm_uuqatihvy.js"], "r17"), {"/c/0m8-uuq4tihvy.js", "/c/kwm_uuqatihvy.js"})

    def test_a_hash_has_a_shortest_and_a_longest_length(self):
        for name, letters, least, most in [
            ("/app.{}.min.js", "0a", 8, 64), ("/{}/app.js", "aB3", 16, 64), ("/_next/static/{}/app.js", "aBc", 21, 21),
            ("/app.{}.js", "aBc", 8, 8), ("/{}.js", "a1x", 10, 64),
            ("/app.{}.js", "x", 8, 8), ("/{}.js", "x", 10, 64),  # These two look like words and need a neighbour.
        ]:
            neighbours = {"/index-BRBmoGS9.js"} if letters == "x" else set()
            for length, counts in [(least - 1, False), (least, True), (most, True), (most + 1, False)]:
                path = name.format((letters * 65)[:length])
                with self.subTest(name=name, letters=letters, length=length):
                    self.assertEqual(path in versioned({path} | neighbours, "r17"), counts)


class Preview(Case):
    """The three servers are tables here."""

    def setUp(self):
        self.a, self.first = demo.preview("A", True)
        self.b, self.second = demo.preview("B", True)
        self.a["origin"], self.b["origin"] = A, B
        self.second.update({path: self.first[path] for path in self.a["assets"]})
        self.back = {**self.first, **{path: self.second[path] for path in self.b["assets"]}}
        self.calls = []
        self.visited = set()

    def get(self, origin, path, validator=None, page=False):
        self.calls.append((origin, path, validator))
        if page:
            self.visited.add((origin, path, bool(validator)))
        return {A: self.first, B: self.second, BACK: self.back}[origin].get(path, MISSING)

    def compare(self, get=None, **change):
        return compare(self.a, {**self.b, **change}, BACK, get or self.get)

    def test_all_three_servers_are_asked_and_the_old_etags_are_tried(self):
        rollback, (a, b, r) = self.compare()
        self.assertEqual((rollback["build"], rollback["origin"]), ("A", BACK))
        pages = {"/", "/orders", "/sw.js", "/version.json"}
        self.assertEqual(set(a), pages | set(self.a["assets"]))
        self.assertEqual(set(b), pages | set(self.a["assets"]) | set(self.b["assets"]))
        self.assertEqual(set(r), set(b))
        etags = {(origin, path): value for origin, path, value in self.calls if value}
        self.assertEqual(etags, {**{(B, p): self.first[p].headers["etag"] for p in ("/", "/orders", "/sw.js")},
                                 **{(BACK, p): self.second[p].headers["etag"] for p in ("/", "/orders", "/sw.js")}})
        # Only the screens are asked for as if somebody opens them. A missing script must not get the page of the app.
        self.assertEqual(self.visited, {(origin, path, again) for path in ("/", "/orders") for origin, again in
                                        [(A, False), (B, False), (BACK, False), (B, True), (BACK, True)]})

    def test_every_answer_belongs_to_its_plan(self):
        script, style = "/assets/B/app.mjs", "/assets/B/app.css"
        for path, answer, code in [
            ("/version.json", self.first["/version.json"], "version_mismatch"), ("/version.json", demo.reply("{}", "text/html"), "version_mismatch"),
            ("/version.json", demo.reply('{"buildId": "B"}', cache="no-cache, max-age=9"), "positive_cache_lifetime"),
            ("/", self.first["/"], "html_build_mismatch"), ("/orders", self.first["/"], "html_build_mismatch"), ("/", demo.reply("{}"), "html_mime"),
            ("/orders", replace(self.second["/orders"], headers={"content-type": "text/html"}), "revalidation_required"),
            ("/sw.js", self.first["/sw.js"], "asset_digest_mismatch"), ("/sw.js", replace(self.second["/sw.js"], headers={"content-type": "text/plain"}), "asset_mime"),
            ("/sw.js", replace(self.second["/sw.js"], headers={"content-type": "text/javascript", "cache-control": "max-age=60"}), "positive_cache_lifetime"),
            (script, self.first["/assets/A/app.mjs"], "asset_digest_mismatch"), (style, MISSING, "unexpected_status"),
            ("/", Response(302, {"location": A}, b""), "unexpected_status"),
        ]:
            if answer is self.first["/assets/A/app.mjs"]:
                answer = replace(answer, body=answer.body + b" ")
            with self.subTest(path=path, code=code):
                table = {**self.second, path: answer}
                self.blocked(code, audit, self.b, lambda origin, name, page: table.get(name, MISSING), at=path)

    def test_a_page_may_only_load_what_the_plan_names(self):
        page = self.first["/"]
        check_document(page, "/", self.a)
        check_document(replace(page, body=page.body.replace(b'<meta name="webapp-build" content="A">', b"")), "/", self.a)
        check_document(replace(page, body=page.body.replace(b"app.mjs", b"app.mjs?dpl=x1")), "/", self.a)
        for old, new, code in [
            (b'content="A"', b'content="B"', "html_build_mismatch"), (b"<head>", b'<head><meta name="webapp-build" content="A">', "html_build_mismatch"),
            (b"<head>", b'<head><base href="/">', "base_not_supported"), (b"app.mjs", b"other.mjs", "undeclared_asset"),
            (b"/assets/A/app.mjs", b"//cdn.invalid/app.mjs", "external_reference"), (b"/assets/A/app.mjs", b"https://cdn.invalid/app.mjs", "external_reference"),
            (b"<script", b"<!--<script", "missing_entry_script"), (b"<head>", b'<head><link rel="preload" as="style" href="/old.css">', "undeclared_asset"),
            (b"<head>", b'<head><link rel="modulepreload" href="/old.mjs">', "undeclared_asset"), (b"<head>", b'<head><link rel="stylesheet">', "external_reference"),
            (b'<link rel="stylesheet" href="/assets/A/app.css">', b'<link rel="stylesheet" href="/assets/A/app.mjs">', "asset_type_mismatch"),
            (b"<title>", b'<title lang="en" lang="de">', "duplicate_html_attributes"), (b"<title>", b"<title>\xff", "html_encoding"),
        ]:
            with self.subTest(new=new):
                self.assertIn(old, page.body)
                self.blocked(code, check_document, replace(page, body=page.body.replace(old, new, 1)), "/", self.a)
        self.assertEqual(references(page, "/"), {"/assets/A/app.css", "/assets/A/app.mjs"})
        relative = replace(page, body=b'<link rel=preload as=script href="x.js?v=1"><link rel=icon href=i.png><script src="../y.js"></script><script>1</script>')
        self.assertEqual(references(relative, "/a/b/c"), {"/a/b/x.js", "/a/y.js"})

    def test_an_address_may_be_written_in_two_ways(self):
        """The folder of a build holds [id], and the page of Next.js names it %5Bid%5D."""
        name = "/_next/static/chunks/app/items/[id]/page-0a1b2c3d4e5f6071.js"
        plan = {**self.a, "assets": {name: "0" * 64}}
        for written in (name, name.replace("[id]", "%5Bid%5D"), name.replace("[id]", "%5bid%5d") + "?dpl=x1"):
            page = demo.reply(f'<script src="{written}"></script>', "text/html", "no-cache")
            with self.subTest(written=written):
                check_document(page, "/", plan)
        page = demo.reply('<script src="/_next/static/chunks/app/items/%5Bname%5D/page-0a1b2c3d4e5f6071.js"></script>', "text/html", "no-cache")
        self.blocked("undeclared_asset", check_document, page, "/", plan, at="/_next/static/chunks/app/items/%5Bname%5D/page-0a1b2c3d4e5f6071.js")

    def test_the_new_server_keeps_the_old_files(self):
        path = next(iter(self.a["assets"]))
        for answer, code in [(MISSING, "previous_asset_missing"), (self.first["/"], "previous_asset_missing"),
                             (replace(self.first[path], headers={"content-type": "text/plain"}), "asset_mime"),
                             (replace(self.first[path], body=b"changed"), "asset_digest_mismatch"),
                             (replace(self.first[path], headers={**self.first[path].headers, "cache-control": "no-cache,"}), "invalid_cache_directives")]:
            with self.subTest(code=code):
                table = {**self.second, path: answer}
                self.blocked(code, self.compare, lambda origin, name, validator=None, page=False: table.get(name, MISSING) if origin == B
                             else self.get(origin, name, validator), at=path, side="after")

    def test_the_plan_of_the_next_build_may_name_the_old_files_too(self):
        """As `pin` writes it from a folder that still has them. Their names hold the ID of the old build, which one plan alone does not tell."""
        self.b["assets"] = {**self.a["assets"], **self.b["assets"]}
        self.compare()
        self.blocked("unversioned_asset", audit, self.b, self.get, at=next(iter(self.a["assets"])))
        self.first["/vendor.js"] = self.second["/vendor.js"] = self.back["/vendor.js"] = demo.reply("1", "text/javascript", IMMUTABLE)
        self.b["assets"]["/vendor.js"] = sha(b"1")
        self.blocked("unversioned_asset", self.compare, at="/vendor.js", side="after")

    def test_the_way_back_keeps_the_new_files_and_the_old_build(self):
        path = next(iter(self.b["assets"]))
        del self.back[path]
        self.blocked("previous_asset_missing", self.compare, at=path, side="rollback")
        self.back = self.second
        self.blocked("html_build_mismatch", self.compare, side="rollback")

    def test_an_old_etag_never_brings_the_old_page_back(self):
        for asked in ("/", "/sw.js"):
            def again(change):
                """The answers of the usual servers, but another one when this address is asked for with the old ETag."""
                def get(origin, path, validator=None, page=False):
                    answer = self.get(origin, path)
                    return change(answer, self.first[path]) if validator and origin == B and path == asked else answer
                return get

            with self.subTest(asked=asked):
                for change in (lambda now, old: Response(304, {}, b""), lambda now, old: old, lambda now, old: replace(now, headers={**now.headers, "content-type": "text/plain"})):
                    self.blocked("old_validator_response", self.compare, again(change), at=asked, side="after")
                self.blocked("positive_cache_lifetime", self.compare, again(lambda now, old: replace(now, headers={**now.headers, "cache-control": "max-age=600"})),
                             at=asked, side="after")
        self.second["/"].headers["etag"] = "W/" + self.first["/"].headers["etag"]
        self.blocked("reused_validator", self.compare, at="/", side="after")

    def test_a_page_may_hold_a_value_for_one_answer_only(self):
        """A token in the page and an ETag of exactly these bytes. No two answers are equal, and that is right."""
        count = itertools.count()

        def with_token(answer):
            if answer.mime != "text/html":
                return answer
            body = answer.body.replace(b"<title>", b'<meta name="csrf-token" content="%d"><title>' % next(count))
            return replace(answer, body=body, headers={**answer.headers, "etag": '"' + sha(body) + '"'})

        self.compare(lambda origin, path, validator=None, page=False: with_token(self.get(origin, path)))

        def old_page(origin, path, validator=None, page=False):
            return with_token(self.first[path] if validator and origin == B else self.get(origin, path))

        self.blocked("html_build_mismatch", self.compare, old_page, at="/", side="after")
        # Without a build ID in the pages, and with the old files in the plan of the new build, only the named files tell them apart.
        marked, named = dict(self.first), dict(self.b["assets"])
        for files, path in itertools.product((self.first, self.second, self.back), ("/", "/orders")):
            files[path] = replace(files[path], body=re.sub(b'<meta name="webapp-build"[^>]*>', b"", files[path].body))
        self.assertNotEqual(self.first, marked)
        for assets, code, place in ((named, "undeclared_asset", "/assets/A/app.css"), ({**self.a["assets"], **named}, "old_validator_response", "/")):
            self.b["assets"] = assets
            self.compare(lambda origin, path, validator=None, page=False: with_token(self.get(origin, path)))
            self.blocked(code, self.compare, old_page, at=place, side="after")

        def wrong_version(origin, path, validator=None, page=False):  # Only a page may differ from answer to answer.
            answer = self.get(origin, path)
            return replace(answer, body=answer.body + b"\n") if validator and path == "/sw.js" else answer

        self.blocked("old_validator_response", self.compare, wrong_version, at="/sw.js", side="after")

    def test_an_address_never_gets_other_bytes(self):
        path = "/assets/A/shared.B.js"
        for plan, files in [(self.a, self.first), (self.b, self.second)]:
            files[path] = demo.reply(plan["build"], "text/javascript", IMMUTABLE)
            plan["assets"] = {**plan["assets"], path: sha(files[path].body)}
        self.back[path] = self.first[path]
        self.blocked("reused_asset_url", self.compare, at=path, side="after")

    def test_both_plans_cover_the_same_ground(self):
        worker = {**self.b["worker"], "cachePrefix": "other"}
        for change in [{"entry": "/app"}, {"target": "/app"}, {"version": "/v.json"}, {"draft": None, "save": None}, {"save": None}, {"live": []},
                       {"storage": []}, {"worker": None}, {"entry": "/app", "live": [], "storage": []}]:
            with self.subTest(change=change):
                self.blocked("incompatible_plans", self.compare, fields=list(change), **change)
        self.blocked("incompatible_plans", self.compare, fields=["worker.cachePrefix"], worker=worker)
        self.blocked("incompatible_plans", self.compare, fields=["worker.path", "worker.cachePrefix"], worker={**worker, "path": "/other.js"})
        self.blocked("same_build", self.compare, build="A")
        self.blocked("worker_unchanged", self.compare, worker=self.a["worker"])
        self.blocked("https_required", compare, self.a, self.b, "http://back.example.invalid", self.get)
        self.assertEqual(self.calls, [])

    def test_the_whole_preview_has_a_size_limit(self):
        big = Response(200, {}, b"x" * MAX_FILE)
        path = "/assets/A/{}.js"
        self.a["assets"] = {path.format(i): sha(big.body) for i in range(17)}
        page = replace(self.first["/"], body=b'<script src="/assets/A/1.js"></script>')
        script = replace(big, headers={"content-type": "text/javascript", "cache-control": "no-store"})
        self.a["worker"] = None
        self.blocked("preview_too_large", audit, self.a, lambda origin, name, page=False, document=page: document if page else script)


class Requests(Case):
    """One GET over a real connection."""

    ANSWERS = {
        "/ok": (200, {"ETag": '"1"', "Set-Cookie": "a=b", "X-Two": "1"}, b"ok"),
        "/moved": (302, {"Location": "/ok"}, b""),
        "/packed": (200, {"Content-Encoding": "gzip"}, b"x"),
        "/short": (200, {"Content-Length": "3"}, b"12345"),
        "/cut": (200, {"Content-Length": "9"}, b"12345"),
        "/big": (200, {}, b"x" * 101),
        "/app/%5Bid%5D/page.js": (200, {}, b"1"),
    }
    SLOW = {"/slow-header": (b"HTTP/1.1 200 OK\r\nX-Slow: ", b"\r\n\r\n"), "/slow-body": (b"HTTP/1.1 200 OK\r\n\r\n", b"")}

    def setUp(self):
        asked = self.asked = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def drip(self, start, end):
                """A good answer that takes two seconds, but is never silent."""
                with contextlib.suppress(OSError):
                    self.wfile.write(start)
                    for _ in range(40):
                        self.wfile.write(b"x")
                        time.sleep(0.05)
                    self.wfile.write(end)

            def do_GET(self):
                asked.append(dict(self.headers))
                if self.path in Requests.SLOW:
                    return self.drip(*Requests.SLOW[self.path])
                status, headers, body = Requests.ANSWERS[self.path]
                if self.headers.get("If-None-Match") == '"1"':
                    status, body = 304, b""
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                if "Content-Length" not in headers:
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.origin = f"http://127.0.0.1:{server.server_port}"

    def test_plain_and_conditional_requests(self):
        answer = fetch(self.origin, "/ok")
        self.assertEqual((answer.status, answer.body, answer.headers["etag"], answer.headers["x-two"]), (200, b"ok", '"1"', "1"))
        self.assertNotIn("set-cookie", answer.headers)
        self.assertEqual(fetch(self.origin, "/ok", '"1"').status, 304)
        self.assertEqual(fetch(self.origin, "/moved").status, 302)
        self.assertEqual([call.get("If-None-Match") for call in self.asked], [None, '"1"', None])
        fetch(self.origin, "/ok", page=True)
        for call, visit in zip(self.asked, (False, False, False, True)):
            self.assertEqual(call["Accept-Encoding"], "identity")
            self.assertNotIn("Cookie", call)
            self.assertNotIn("Authorization", call)
            self.assertEqual((call.get("Sec-Fetch-Mode"), call.get("Sec-Fetch-Dest"), call["Accept"]),
                             ("navigate", "document", "text/html,*/*;q=0.8") if visit else (None, None, "*/*"))

    def test_a_folder_in_brackets_is_asked_for_as_browsers_do(self):
        """Next.js writes [id] as %5Bid%5D into its pages. Some servers know only this form, some refuse the other one."""
        self.assertEqual(fetch(self.origin, "/app/[id]/page.js").body, b"1")
        self.assertEqual(fetch(self.origin, "/app/%5Bid%5D/page.js").body, b"1")

    def test_answers_that_cannot_be_compared(self):
        self.blocked("unexpected_encoding", fetch, self.origin, "/packed", at="/packed")
        self.blocked("response_too_large", fetch, self.origin, "/big", limit=100, at="/big")
        self.blocked("invalid_validator", fetch, self.origin, "/ok", "unquoted", at="/ok")
        self.blocked("invalid_request_path", fetch, self.origin, "//ok")
        self.assertEqual(fetch(self.origin, "/short").body, b"123")
        self.blocked("length_mismatch", fetch, self.origin, "/cut", at="/cut")
        with tempfile.TemporaryFile():  # nobody listens on this port any more
            self.blocked("request_failed", fetch, "http://127.0.0.1:1", "/ok", at="/ok")

    def test_a_whole_answer_has_a_time_limit(self):
        for path in self.SLOW:
            with self.subTest(path), patch("cachekit.policy.WHOLE", 0.4):
                self.blocked("request_failed", fetch, self.origin, path, at=path)
        with patch("cachekit.policy.WHOLE", -1):  # The time was over before the next byte came.
            self.blocked("request_failed", fetch, self.origin, "/ok", at="/ok")
        self.assertEqual(fetch(self.origin, "/slow-body").body, b"x" * 40)  # Slow alone is no reason to stop.


class Pinning(Case):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "dist"
        self.source, self.out = Path(folder.name) / "a.source.json", Path(folder.name) / "a.json"
        self.plan, files = demo.preview("A", True)
        self.plan["origin"] = A
        for path in [*self.plan["assets"], "/sw.js", "/version.json"]:
            self.write(path, files[path].body)
        self.write("/logo.svg", b"<svg/>")
        self.template = {key: value for key, value in self.plan.items() if key not in ("assets", "build", "version")}
        self.template["worker"] = {"path": "/sw.js", "cachePrefix": "demo"}

    def write(self, path, data):
        file = self.root / path[1:]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)

    def pin(self, **change):
        self.source.write_text(json.dumps({**self.template, **change}), encoding="utf-8")
        return pin(self.source, self.root, self.out)

    def test_files_and_build_come_from_the_folder(self):
        self.assertEqual(self.pin(), self.plan)
        self.assertEqual(read_plan(self.out), self.plan)
        with self.assertRaises(FileExistsError):
            self.pin()

    def test_a_template_may_name_everything(self):
        names = list(self.plan["assets"])[:2]
        plan = self.pin(assets=names, build="r17", version={"path": "/version.json", "key": "id"}, worker=None)
        self.assertEqual((list(plan["assets"]), plan["build"], plan["version"]["key"], plan["worker"]), (names, "r17", "id", None))

    def test_another_version_file_is_read_with_its_key(self):
        self.write("/_app/version.json", b'{"version": "1798000000000"}')
        self.assertEqual(self.pin(version={"path": "/_app/version.json", "key": "version"})["build"], "1798000000000")

    def test_mistakes_leave_no_plan(self):
        for change, code in [
            ({"assets": ["/assets/A/app.mjs"] * 2}, "invalid_asset_list"), ({"assets": []}, "invalid_asset_list"),
            ({"assets": ["/../a.js"]}, "invalid_asset_list"), ({"assets": ["https://example.invalid/a.js"]}, "invalid_asset_list"),
            ({"assets": ["/logo.svg"]}, "invalid_asset"), ({"version": "version.json"}, "invalid_version"), ({"version": None}, "invalid_version"),
            ({"version": {"path": "/version.json"}}, "invalid_version"), ({"version": ["/version.json", "buildId"]}, "invalid_version"),
            ({"version": {"path": "/version.json", "key": "id"}}, "invalid_build"), ({"worker": {"path": "/sw.js"}}, "invalid_worker"),
            ({"worker": {"path": "sw.js", "cachePrefix": "demo"}}, "invalid_worker"), ({"origin": "http://a.example.invalid"}, "https_required"),
        ]:
            with self.subTest(change=change):
                self.blocked(code, self.pin, **change)
                self.assertFalse(self.out.exists())
        # A wrong name is found before a file is missed because of it.
        self.blocked("invalid_plan_fields", self.pin, fields=["verison"], verison="/v.json", assets=["/missing.js"])
        del self.template["entry"]
        self.blocked("invalid_plan_fields", self.pin, fields=["entry"])
        self.template["entry"] = "/"
        with self.assertRaises(FileNotFoundError):
            self.pin(assets=["/missing.js"])
        self.write("/empty.js", b"")
        self.blocked("invalid_asset_size", self.pin, at="/empty.js")
        (self.root / "empty.js").unlink()
        with patch("cachekit.pin.MAX_TOTAL", 5000):
            self.blocked("preview_too_large", self.pin)
        self.assertFalse(self.out.exists())

    def test_links_are_refused(self):
        try:
            (self.root / "copy.js").hardlink_to(self.root / "assets/A/app.mjs")
        except OSError:
            self.skipTest("no hard links here")
        self.blocked("invalid_input_file", self.pin)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()

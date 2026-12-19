"""Check a declared, public staging surface. No URL discovery, cookies or redirects."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from html.parser import HTMLParser
import http.client
import json
from pathlib import Path
import re
import ssl
from urllib.parse import urljoin, urlsplit

MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 48 * 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
DIGEST = re.compile("[0-9a-f]{64}")
MIMES = {".js": ("text/javascript", "application/javascript"),
         ".mjs": ("text/javascript", "application/javascript"),
         ".css": ("text/css",)}


class Blocked(ValueError):
    """Only controlled codes go to the caller. Never include a URL or body."""


def require(ok, code):
    if not ok:
        raise Blocked(code)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def obj(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate_json_key")
    return dict(pairs)


def json_object(data):
    try:
        value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=obj,
                           parse_constant=lambda _: require(False, "invalid_json"))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise Blocked("invalid_json") from error
    require(isinstance(value, dict), "expected_object")
    return value


def valid_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def valid_hash(value):
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def valid_path(value, query=False):
    if not isinstance(value, str) or not 1 <= len(value) <= 512:
        return False
    path, sep, args = value.partition("?")
    return (bool(re.fullmatch(r"/[A-Za-z0-9_.~/-]*", path)) and "//" not in path
            and not set(path.split("/")).intersection({".", ".."})
            and (not sep or (query and bool(re.fullmatch(r"[A-Za-z0-9&=._~-]+", args)))))


def check_origin(origin):
    require(isinstance(origin, str) and len(origin) <= 300, "invalid_origin")
    require(re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", origin), "invalid_origin")
    try:
        parts = urlsplit(origin)
        require(parts.hostname and parts.port != 0, "invalid_origin")
    except ValueError as error:
        raise Blocked("invalid_origin") from error
    require(parts.scheme == "https" or parts.hostname in {"localhost", "127.0.0.1"}, "https_required")


def asset_versioned(path, build, digest):
    # A release directory, release filename token, or a prefix of the actual byte digest.
    boundary = r"(?:^|[./_-])" + re.escape(build) + r"(?:$|[./_-])"
    path = path.rsplit(".", 1)[0]
    tokens = re.findall(r"(?<![a-zA-Z0-9])[a-f0-9]{8,64}(?![a-zA-Z0-9])", path)
    return bool(re.search(boundary, path)) or any(digest.startswith(token) for token in tokens)


def validate(plan):
    keys = {"schema", "origin", "build", "entry", "target", "version", "assets", "api", "worker", "draft", "storage"}
    require(isinstance(plan, dict) and set(plan) == keys, "invalid_plan_fields")
    require(type(plan["schema"]) is int and plan["schema"] == 1, "unsupported_plan")
    check_origin(plan["origin"])
    require(valid_id(plan["build"]) and type(plan["draft"]) is bool, "invalid_build_or_draft")
    storage = plan["storage"]
    require(isinstance(storage, list) and all(k in ("localStorage", "indexedDB") for k in storage)
            and len(set(storage)) == len(storage), "invalid_storage")
    entry, target, version = (plan[k] for k in ("entry", "target", "version"))
    require(valid_path(entry, True) and valid_path(target, True) and valid_path(version), "invalid_path")
    paths = [entry, target, version]
    assets = plan["assets"]
    require(isinstance(assets, dict) and 1 <= len(assets) <= 128, "invalid_asset_count")
    for path, digest in assets.items():
        require(valid_path(path) and Path(path).suffix in MIMES and valid_hash(digest), "invalid_asset")
        require(asset_versioned(path, plan["build"], digest), "unversioned_asset")
        paths.append(path)
    api = plan["api"]
    if api is not None:
        require(isinstance(api, dict) and set(api) == {"path", "apiVersion"} and
                valid_path(api["path"]) and valid_id(api["apiVersion"]), "invalid_api")
        paths.append(api["path"])
    worker = plan["worker"]
    if worker is not None:
        require(isinstance(worker, dict) and set(worker) == {"path", "sha256", "cachePrefix"}
                and valid_path(worker["path"]) and worker["path"].endswith(".js")
                and valid_hash(worker["sha256"]) and valid_id(worker["cachePrefix"]), "invalid_worker")
        paths.append(worker["path"])
    require(len(paths) == len(set(paths)), "duplicate_path")
    return plan


def read_plan(filename):
    f = Path(filename)
    require(f.is_file() and f.stat().st_size <= 128 * 1024, "invalid_plan_file")
    return validate(json_object(f.read_bytes()))


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    @property
    def mime(self):
        return self.headers.get("content-type", "").split(";")[0].strip().lower()


def fetch(origin, path, validator=None):
    """Only GET an explicitly configured public route. No ambient auth or redirect handling."""
    check_origin(origin)
    require(valid_path(path, True), "invalid_request_path")
    parts = urlsplit(origin)
    if parts.scheme == "https":
        connection = http.client.HTTPSConnection(parts.hostname, parts.port, timeout=8,
                                                  context=ssl.create_default_context())
    else:
        connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=8)
    try:
        request_headers = {"Accept-Encoding": "identity", "User-Agent": "webapp7-cache-check/1"}
        if validator is not None:
            require(valid_etag(validator), "invalid_validator")
            request_headers["If-None-Match"] = validator
        connection.request("GET", path, headers=request_headers)
        r = connection.getresponse()
        headers = {}
        for key, value in r.getheaders():
            name = key.lower()
            # Retain only the metadata needed for verification or local playback.
            if name in {"content-type", "cache-control", "etag", "age", "cdn-cache-control",
                        "cloudflare-cdn-cache-control", "surrogate-control", "content-encoding",
                        "cache-status", "cf-cache-status", "x-cache"}:
                require(not any(c in value for c in "\r\n\0"), "invalid_response_header")
                headers[name] = (headers[name] + "," if name in headers else "") + value.strip()
        require(headers.get("content-encoding", "identity").lower() == "identity", "unexpected_encoding")
        data = r.read(MAX_FILE + 1)
        require(len(data) <= MAX_FILE, "response_too_large")
        if r.getheader("Content-Length") is not None:
            require(r.getheader("Content-Length").strip() == str(len(data)), "length_mismatch")
        return Response(r.status, headers, data)
    except (OSError, http.client.HTTPException) as error:
        raise Blocked("request_failed") from error
    finally:
        connection.close()


def directives(value):
    result = {}
    for part in value.split(","):
        key, sep, arg = part.strip().partition("=")
        name = key.strip().lower()
        require(name and name not in result, "invalid_cache_directives")
        result[name] = arg.strip() if sep else None
    return result


def valid_etag(value):
    return isinstance(value, str) and re.fullmatch(r'(?:W/)?"[!#-~]*"', value) is not None


def fresh(headers, *, api=False):
    cc = directives(headers.get("cache-control", ""))
    for key in ("cache-control", "cdn-cache-control", "cloudflare-cdn-cache-control", "surrogate-control"):
        if key not in headers:
            continue
        policy = directives(headers[key])
        require(not (policy.keys() & {"immutable", "stale-while-revalidate", "stale-if-error"}),
                "stale_policy")
        for directive in ("s-maxage", "max-age"):
            require(policy.get(directive, "0") == "0", "positive_cache_lifetime")
        for directive in ("no-store", "no-cache", "private", "public"):
            require(policy.get(directive) is None, "qualified_cache_directive")
        if key != "cache-control":
            require("no-store" in policy or ("no-cache" in policy and "no-store" not in cc), "edge_policy")
        if api or "no-store" in cc:
            require("public" not in policy, "public_sensitive_response")
    if "no-store" in cc:
        require(headers.get("age", "0") == "0", "cached_no_store")
        for key in ("cache-status", "cf-cache-status", "x-cache"):
            require(not re.search(r"\b(?:hit|stale|updating)\b", headers.get(key, ""), re.I), "cached_no_store")
    else:
        require(not api and "no-cache" in cc and valid_etag(headers.get("etag")), "revalidation_required")


class Entry(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.assets = []

    def handle_starttag(self, tag, attributes):
        a = dict(attributes)
        require(len(a) == len(attributes), "duplicate_html_attributes")
        require(tag != "base", "base_not_supported")
        if tag == "meta" and a.get("name") == "webapp-build":
            self.ids.append(a.get("content"))
        if tag == "script" and "src" in a:
            self.assets.append((a["src"], "script"))
        if tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "preload" in rel and (a.get("as") or "").lower() in ("script", "style"):
                self.assets.append((a.get("href"), a["as"].lower()))
            if "stylesheet" in rel or "modulepreload" in rel:
                self.assets.append((a.get("href"), "style" if "stylesheet" in rel else "script"))


def check_document(response, path, plan):
    require(response.mime == "text/html", "html_mime")
    fresh(response.headers)
    html = Entry()
    html.feed(response.body.decode("utf-8-sig"))
    html.close()
    require(html.ids == [plan["build"]], "html_build_mismatch")
    require(any(kind == "script" for _, kind in html.assets), "missing_entry_script")
    for ref, kind in html.assets:
        require(ref and ref == ref.strip() and not ref.startswith("//") and not urlsplit(ref).scheme,
                "external_reference")
        target = urljoin(path, ref)
        require(target in plan["assets"], "undeclared_asset")
        require((kind == "style") == target.endswith(".css"), "asset_type_mismatch")


def check_asset(response, path, digest, *, precache=False):
    require(response.mime in MIMES[Path(path).suffix], "asset_mime")
    require(response.body and sha(response.body) == digest, "asset_digest_mismatch")
    cc = directives(response.headers.get("cache-control", ""))
    if "max-age" in cc:
        require(re.fullmatch("[0-9]+", cc["max-age"] or ""), "invalid_asset_lifetime")
    require(not ({"public", "private"} <= cc.keys()), "conflicting_asset_policy")
    if "immutable" in cc or precache:
        require("immutable" in cc and not (cc.keys() & {"no-store", "no-cache"})
                and cc["immutable"] is None and (cc.get("max-age") or "").strip("0"), "invalid_immutable_policy")
    if precache:
        require("public" in cc and cc["public"] is None, "public_asset_required")
    require(cc.keys() & {"no-cache", "no-store", "max-age"}, "missing_asset_policy")


def audit(plan, get=fetch):
    """Check one preview. A preflight alone cannot pass the browser gate."""
    validate(plan)
    data = {}
    size = 0

    def load(path):
        nonlocal size
        result = get(plan["origin"], path)
        require(result.status == 200, "unexpected_status")
        size += len(result.body)
        require(size <= MAX_TOTAL, "preview_too_large")
        data[path] = result
        return result

    for key in ("entry", "target"):
        check_document(load(plan[key]), plan[key], plan)
    for path, digest in plan["assets"].items():
        check_asset(load(path), path, digest, precache=bool(plan["worker"]))
    if plan["api"]:
        api = plan["api"]
        result = load(api["path"])
        require(result.mime == "application/json", "api_mime")
        fresh(result.headers, api=True)
        require(json_object(result.body).get("apiVersion") == api["apiVersion"], "api_version_mismatch")
    if plan["worker"]:
        w = plan["worker"]
        result = load(w["path"])
        check_asset(result, w["path"], w["sha256"])
        fresh(result.headers)
    version = load(plan["version"])
    fresh(version.headers)
    require(version.mime == "application/json" and
            json_object(version.body).get("buildId") == plan["build"], "version_mismatch")
    return data


def pair(before, after, get=fetch):
    """Pin both builds and prove that the candidate still serves old code."""
    validate(before)
    validate(after)
    require(before["build"] != after["build"], "same_build")
    require(set(before["storage"]) == set(after["storage"]), "storage_scope_changed")
    for field in ("entry", "target", "version", "draft"):
        require(before[field] == after[field], "incompatible_plans")
    for field in ("api", "worker"):
        first, second = before[field], after[field]
        require(bool(first) == bool(second), "scope_changed")
        if first:
            require(first["path"] == second["path"], "endpoint_changed")
    if before["worker"]:
        require(before["worker"]["cachePrefix"] == after["worker"]["cachePrefix"], "worker_scope_changed")
        require(before["worker"]["sha256"] != after["worker"]["sha256"], "worker_unchanged")
    a, b = audit(before, get), audit(after, get)
    for path in sorted(a.keys() & b.keys()):
        left, right = a[path], b[path]
        if left.body == right.body or not left.headers.get("etag"):
            continue
        old = left.headers["etag"]
        require(valid_etag(old) and old.removeprefix("W/") != right.headers.get("etag", "").removeprefix("W/"),
                "reused_validator")
        # Repeat on the candidate with a validator actually held by an old tab.
        # A mistaken 304 can keep the previous entry alive despite correct-looking headers.
        if path not in before["assets"]:
            checked = get(after["origin"], path, old)
            require(checked.status == 200 and checked.body == right.body and checked.mime == right.mime,
                    "old_validator_response")
            fresh(checked.headers, api=bool(after["api"] and after["api"]["path"] == path))
    for path, digest in before["assets"].items():
        if path in after["assets"]:
            require(digest == after["assets"][path], "reused_asset_url")
        else:
            retained = get(after["origin"], path)
            require(retained.status == 200, "previous_asset_missing")
            check_asset(retained, path, digest)
            b[path] = retained
    return a, b

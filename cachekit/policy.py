"""Read a plan and check over HTTP what a test server delivers. Only addresses named in the plan are asked."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from html.parser import HTMLParser
import http.client
import io
import json
from pathlib import Path
import re
import ssl
import time
from urllib.parse import unquote, urljoin, urlsplit

MAX_FILES = 1000
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
MAX_PLAN = 512 * 1024
SILENCE = 8.0  # seconds that a server may be silent
WHOLE = 30.0  # seconds that one whole answer may take
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
DIGEST = re.compile("[0-9a-f]{64}")
MIMES = {".js": ("text/javascript", "application/javascript"),
         ".mjs": ("text/javascript", "application/javascript"),
         ".css": ("text/css",)}
REQUIRED = {"schema", "origin", "build", "entry", "target", "version", "assets"}
DEFAULTS = {"live": [], "draft": None, "save": None, "worker": None, "storage": []}
# What a browser sends when it opens a page. Some servers answer with the app only then.
VISIT = {"Accept": "text/html,*/*;q=0.8", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}


class Blocked(ValueError):
    """A reason code for the report, with an address of the plan if one is meant. Never a body or an origin."""

    def __init__(self, code, path=None):
        super().__init__(code)
        self.code = code
        self.path = path if valid_path(path, True) else None
        self.side = None
        self.details = {}


def require(ok, code, path=None):
    if not ok:
        raise Blocked(code, path)


def require_none(fields, code):
    """Stop and name these fields. Their names come from a file of the user, so only a few are shown, and not at any length."""
    if fields:
        error = Blocked(code)
        error.details["fields"] = [name[:40] for name in fields[:10]]
        raise error


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pairs(rows):
    require(len(dict(rows)) == len(rows), "duplicate_json_key")
    return dict(rows)


def json_object(data):
    try:
        value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=pairs,
                           parse_constant=lambda _: require(False, "invalid_json"))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise Blocked("invalid_json") from error
    require(isinstance(value, dict), "invalid_json")
    return value


def valid_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def valid_hash(value):
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def valid_path(value, query=False):
    """A path from the root in the characters that bundlers and routers use."""
    if not isinstance(value, str) or not 1 <= len(value) <= 512:
        return False
    path, mark, args = value.partition("?")
    return (bool(re.fullmatch(r"/(?:[A-Za-z0-9_.~/()\[\]@+$,-]|%[0-9A-Fa-f]{2})*", path)) and "//" not in path
            and not set(path.split("/")).intersection({".", ".."})
            and (not mark or (query and bool(re.fullmatch(r"(?:[A-Za-z0-9&=._~+-]|%[0-9A-Fa-f]{2})+", args)))))


def valid_text(value):
    return isinstance(value, str) and 0 < len(value) <= 300 and value.isprintable()


def check_origin(origin):
    require(isinstance(origin, str) and len(origin) <= 300, "invalid_origin")
    require(re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", origin), "invalid_origin")
    try:
        parts = urlsplit(origin)
        require(parts.hostname and parts.port != 0, "invalid_origin")
    except ValueError as error:
        raise Blocked("invalid_origin") from error
    require(parts.scheme == "https" or parts.hostname in {"localhost", "127.0.0.1"}, "https_required")


def valid_version(version):
    return valid_path(version) or (isinstance(version, dict) and set(version) == {"path", "key"}
                                   and valid_path(version["path"]) and valid_id(version["key"]))


def version_of(plan):
    """Address of the version file and the key that holds the build ID."""
    version = plan["version"]
    return (version, "buildId") if isinstance(version, str) else (version["path"], version["key"])


def documents(plan):
    """The pages that the browser opens, each once."""
    pages = [plan["entry"], plan["target"]]
    if plan["draft"] and plan["draft"]["page"] not in pages:
        pages.append(plan["draft"]["page"])
    return pages


def check_fields(plan, later=()):
    """`later`: fields that `pin` fills in itself."""
    require(isinstance(plan, dict), "invalid_plan_fields")
    require(type(plan.get("schema")) is int and plan["schema"] == 2, "unsupported_plan")
    names = set(plan)
    require_none(sorted(REQUIRED - names - set(later)) + sorted(names - REQUIRED - set(DEFAULTS)), "invalid_plan_fields")


def validate(plan):
    """Check a plan and fill in what was left out."""
    check_fields(plan)
    plan = {**DEFAULTS, **plan}
    check_origin(plan["origin"])
    require(valid_id(plan["build"]), "invalid_build")
    require(valid_path(plan["entry"], True) and valid_path(plan["target"], True), "invalid_path")
    require(valid_version(plan["version"]), "invalid_version")
    assets = plan["assets"]
    require(isinstance(assets, dict) and 1 <= len(assets) <= MAX_FILES, "invalid_asset_count")
    for path, digest in assets.items():
        require(valid_path(path) and Path(path).suffix in MIMES and valid_hash(digest), "invalid_asset", path)
    live = plan["live"]
    require(isinstance(live, list) and len(live) <= 20 and all(valid_path(p) and p != "/" for p in live), "invalid_live")
    draft, save = plan["draft"], plan["save"]
    if draft is not None:
        require(isinstance(draft, dict) and set(draft) == {"page", "field"} and valid_path(draft["page"], True)
                and valid_text(draft["field"]), "invalid_draft")
    if save is not None:
        require(draft is not None and isinstance(save, dict) and set(save) == {"button", "request", "answer"}
                and valid_text(save["button"]) and valid_path(save["request"]) and isinstance(save["answer"], dict), "invalid_save")
    worker = plan["worker"]
    if worker is not None:
        require(isinstance(worker, dict) and set(worker) == {"path", "sha256", "cachePrefix"}
                and valid_path(worker["path"]) and worker["path"].endswith(".js")
                and valid_hash(worker["sha256"]) and valid_id(worker["cachePrefix"]), "invalid_worker")
    storage = plan["storage"]
    require(isinstance(storage, list) and all(k in ("localStorage", "indexedDB") for k in storage)
            and len(set(storage)) == len(storage), "invalid_storage")
    paths = documents(plan) + [version_of(plan)[0]] + list(assets) + ([worker["path"]] if worker else [])
    require(len(paths) == len(set(paths)) and plan["entry"] != plan["target"], "duplicate_path")
    require(not any(path.startswith(tuple(live)) for path in paths), "live_covers_checked_path")
    return plan


def read_plan(filename):
    file = Path(filename)
    require(file.is_file() and file.stat().st_size <= MAX_PLAN, "invalid_plan_file")
    return validate(json_object(file.read_bytes()))


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]
    body: bytes
    origin: str = field(default="", compare=False)  # the test server that sent it

    @property
    def mime(self):
        return self.headers.get("content-type", "").split(";")[0].strip().lower()


class InTime(io.RawIOBase):
    """What a server sends. Neither the header nor the body may go on for ever, one byte at a time."""

    def __init__(self, sock, source, silence, end):
        super().__init__()
        self.sock, self.source, self.silence, self.end = sock, source, silence, end

    def readable(self):
        return True

    def readinto(self, buffer):
        left = self.end - time.monotonic()
        if left <= 0:
            raise TimeoutError("the answer takes too long")
        self.sock.settimeout(min(left, self.silence))
        return self.source.readinto(buffer)

    def close(self):
        self.source.close()
        super().close()


def connect(origin, silence, whole):
    """A connection to a test server. Its answer, header and body together, has `whole` seconds to arrive."""
    parts = urlsplit(origin)
    if parts.scheme == "https":
        connection = http.client.HTTPSConnection(parts.hostname, parts.port, timeout=silence,
                                                 context=ssl.create_default_context())
    else:
        connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=silence)
    end = time.monotonic() + whole

    def in_time(sock, *args, **options):
        answer = http.client.HTTPResponse(sock, *args, **options)
        answer.fp = io.BufferedReader(InTime(sock, answer.fp.detach(), silence, end))
        return answer

    connection.response_class = in_time
    return connection


def fetch(origin, path, validator=None, page=False, limit=MAX_FILE):
    """One GET without cookies, credentials or redirects. `page`: as if somebody opens this address."""
    check_origin(origin)
    require(valid_path(path, True), "invalid_request_path")
    connection = connect(origin, SILENCE, WHOLE)
    answer = None
    try:
        headers = {"Accept": "*/*", "Accept-Encoding": "identity", "User-Agent": "webapp7-cachekit/2", **(VISIT if page else {})}
        if validator is not None:
            require(valid_etag(validator), "invalid_validator", path)
            headers["If-None-Match"] = validator
        # As a browser asks for it: the pages of Next.js name the folder [id] as %5Bid%5D.
        connection.request("GET", path.replace("[", "%5B").replace("]", "%5D"), headers=headers)
        answer = connection.getresponse()
        kept = {}
        for key, value in answer.getheaders():
            name = key.lower()
            if name in {"set-cookie", "connection", "keep-alive", "transfer-encoding", "content-length", "date", "server"}:
                continue
            require(not any(c in value for c in "\r\n\0"), "invalid_response_header", path)
            kept[name] = (kept[name] + "," if name in kept else "") + value.strip()
        require(kept.get("content-encoding", "identity").lower() == "identity", "unexpected_encoding", path)
        data = answer.read(limit + 1)
        require(len(data) <= limit, "response_too_large", path)
        length = answer.getheader("Content-Length")
        require(length is None or answer.status == 304 or length.strip() == str(len(data)), "length_mismatch", path)
        return Response(answer.status, kept, data, origin)
    except (OSError, http.client.HTTPException) as error:
        raise Blocked("request_failed", path) from error
    finally:
        if answer:
            answer.close()
        connection.close()


def directives(value):
    result = {}
    for part in value.split(","):
        key, mark, arg = part.strip().partition("=")
        name, arg = key.strip().lower(), arg.strip() if mark else None
        # Two header lines may say the same: nginx adds its own one to that of the app.
        require(name and result.get(name, arg) == arg, "invalid_cache_directives")
        result[name] = arg
    return result


def valid_etag(value):
    return isinstance(value, str) and re.fullmatch(r'(?:W/)?"[!#-~]*"', value) is not None


def revalidated(headers):
    """True if the browser has to ask again before it uses this answer, and can recognise a change."""
    if "cache-control" not in headers:
        return False
    cc = directives(headers["cache-control"])
    if "no-store" in cc:
        return True
    asks = "no-cache" in cc or (cc.get("max-age") == "0" and "must-revalidate" in cc)
    return asks and valid_etag(headers.get("etag"))


def fresh(headers):
    """A page, the version file or a worker must never be used without asking the server."""
    for key in ("cache-control", "cdn-cache-control", "cloudflare-cdn-cache-control", "surrogate-control"):
        if key not in headers:
            continue
        policy = directives(headers[key])
        require(not (policy.keys() & {"immutable", "stale-while-revalidate", "stale-if-error"}), "stale_policy")
        for name in ("s-maxage", "max-age"):
            require(policy.get(name, "0") == "0", "positive_cache_lifetime")
        for name in ("no-store", "no-cache", "private", "public"):
            require(policy.get(name) is None, "qualified_cache_directive")
    require(revalidated(headers), "revalidation_required")
    if "no-store" in directives(headers["cache-control"]):
        require(headers.get("age", "0") == "0", "cached_no_store")
        for key in ("cache-status", "cf-cache-status", "x-cache"):
            require(not re.search(r"\b(?:hit|stale|updating)\b", headers.get(key, ""), re.I), "cached_no_store")


class Page(HTMLParser):
    """Build ID, scripts and style sheets of one HTML page."""

    def __init__(self):
        super().__init__()
        self.ids = []
        self.files = []

    def handle_starttag(self, tag, attributes):
        a = dict(attributes)
        require(len(a) == len(attributes), "duplicate_html_attributes")
        require(tag != "base", "base_not_supported")
        if tag == "meta" and a.get("name") == "webapp-build":
            self.ids.append(a.get("content"))
        if tag == "script" and "src" in a:
            self.files.append((a["src"], "script"))
        if tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "preload" in rel and (a.get("as") or "").lower() in ("script", "style"):
                self.files.append((a.get("href"), a["as"].lower()))
            if "stylesheet" in rel or "modulepreload" in rel:
                self.files.append((a.get("href"), "style" if "stylesheet" in rel else "script"))


def read_page(response, path):
    page = Page()
    try:
        page.feed(response.body.decode("utf-8-sig"))
    except UnicodeError as error:
        raise Blocked("html_encoding", path) from error
    page.close()
    return page


def references(response, path):
    """Addresses of the scripts and style sheets that this page names. A query such as ?dpl= is left out."""
    return {urljoin(path, ref).partition("?")[0] for ref, _ in read_page(response, path).files if ref}


def check_document(response, path, plan):
    require(response.mime == "text/html", "html_mime", path)
    fresh(response.headers)
    page = read_page(response, path)
    require(page.ids in ([], [plan["build"]]), "html_build_mismatch", path)
    require(any(kind == "script" for _, kind in page.files), "missing_entry_script", path)
    names = {unquote(name) for name in plan["assets"]}  # Next.js writes the folder [id] as %5Bid%5D.
    for ref, kind in page.files:
        require(ref and ref == ref.strip() and not ref.startswith("//") and not urlsplit(ref).scheme,
                "external_reference", path)
        target = urljoin(path, ref).partition("?")[0]
        require(unquote(target) in names, "undeclared_asset", target)
        require((kind == "style") == target.endswith(".css"), "asset_type_mismatch", target)


def versioned(paths, *builds):
    """The addresses that change whenever the bytes change, as far as a name can tell.

    Accepted are the ID of a build or at least eight hex digits as a part of the address, a folder with a hash as its
    name, and what bundlers write at the end of a file name: index-BRBmoGS9.js, chunk-DEFJT7KY.js. A hash of
    letters only looks like a word. It counts if at least half of the names in its folder have a clear hash.
    """
    part = re.compile("(?:^|[./_-])(?:" + "|".join(map(re.escape, builds)) + "|[0-9a-f]{8,64})(?:$|[./_-])")
    folder = re.compile(r"(?=.*[0-9])(?=.*[a-z])(?=.*[A-Z])[A-Za-z0-9_-]{16,64}")  # not /InventoryManagement/
    clear, likely, neighbours = set(), set(), {}
    for path in paths:
        stem = path.rpartition(".")[0]
        place, _, name = stem.rpartition("/")
        neighbours.setdefault(place, set()).add(path)
        end = re.search(r"(?:^|[-._])([A-Za-z0-9_-]{8})$", name)
        if (part.search(stem) or any(map(folder.fullmatch, place.split("/")))
                or re.search("/_next/static/[A-Za-z0-9_-]{21}/", path)  # The build ID of Next.js may have no digit.
                or (end and re.search("[0-9]|[a-z][A-Z]|[A-Z]{2}", end[1]))
                or re.fullmatch("(?=.*[0-9])[A-Za-z0-9_-]{10,64}", name)):
            clear.add(path)
        elif end or re.fullmatch("[A-Za-z0-9_-]{10,64}", name):
            likely.add(path)
    return clear.union(*(group & likely for group in neighbours.values() if 2 * len(group & clear) >= len(group)))


def check_asset(response, path, digest, changes, *, precache=False):
    """`changes`: the address is another one whenever the bytes are others."""
    require(response.mime in MIMES[Path(path).suffix], "asset_mime", path)
    require(response.body and sha(response.body) == digest, "asset_digest_mismatch", path)
    cc = directives(response.headers["cache-control"]) if response.headers.get("cache-control") else {}
    require(cc.keys() & {"no-cache", "no-store", "max-age"}, "missing_asset_policy", path)
    require("max-age" not in cc or re.fullmatch("[0-9]+", cc["max-age"] or ""), "invalid_asset_lifetime", path)
    require(not ({"public", "private"} <= cc.keys()), "conflicting_asset_policy", path)
    if "immutable" in cc or precache:
        require("immutable" in cc and not (cc.keys() & {"no-store", "no-cache"})
                and cc["immutable"] is None and (cc.get("max-age") or "").strip("0"), "invalid_immutable_policy", path)
    if precache:
        require("public" in cc and cc["public"] is None, "public_asset_required", path)
    # A name without a hash is fine as long as the browser asks every time.
    require(changes or revalidated(response.headers), "unversioned_asset", path)


def named(path, check, *args, **options):
    """Add the address to a reason that has none."""
    try:
        check(*args, **options)
    except Blocked as error:
        error.path = error.path or path
        raise


def audit(plan, get=fetch, other=None):
    """Check one test server. This alone never allows a deployment. `other`: the build whose files are still there."""
    data = {}
    size = 0

    def load(path, page=False):
        nonlocal size
        result = get(plan["origin"], path, page=page)
        require(result.status == 200, "unexpected_status", path)
        size += len(result.body)
        require(size <= MAX_TOTAL, "preview_too_large")
        data[path] = result
        return result

    for path in documents(plan):
        named(path, check_document, load(path, page=True), path, plan)
    names = versioned(plan["assets"], plan["build"], other or plan["build"])
    for path, digest in plan["assets"].items():
        named(path, check_asset, load(path), path, digest, path in names, precache=bool(plan["worker"]))
    if plan["worker"]:
        path = plan["worker"]["path"]
        worker = load(path)
        require(worker.mime in MIMES[".js"], "asset_mime", path)
        require(sha(worker.body) == plan["worker"]["sha256"], "asset_digest_mismatch", path)
        named(path, fresh, worker.headers)
    path, key = version_of(plan)
    version = load(path)
    named(path, fresh, version.headers)
    require(version.mime == "application/json" and json_object(version.body).get(key) == plan["build"], "version_mismatch", path)
    return data


def on(side, run, *args):
    """Name the server that a reason belongs to."""
    try:
        return run(*args)
    except Blocked as error:
        error.side = error.side or side
        raise


def compare(before, after, origin, get=fetch):
    """Check the three test servers: the live build, the next one, and the old one again after a rollback."""
    check_origin(origin)
    require(before["build"] != after["build"], "same_build")
    differ = [field for field in ("entry", "target", "version", "draft", "save", "live") if before[field] != after[field]]
    differ += ["storage"] if set(before["storage"]) != set(after["storage"]) else []
    if before["worker"] and after["worker"]:
        differ += ["worker." + key for key in ("path", "cachePrefix") if before["worker"][key] != after["worker"][key]]
    elif before["worker"] or after["worker"]:
        differ += ["worker"]
    require_none(differ, "incompatible_plans")
    if before["worker"]:
        require(before["worker"]["sha256"] != after["worker"]["sha256"], "worker_unchanged", before["worker"]["path"])
    rollback = {**before, "origin": origin}
    a = on("before", audit, before, get, after["build"])
    b = on("after", audit, after, get, before["build"])
    r = on("rollback", audit, rollback, get, after["build"])
    on("after", carry_over, before, after, a, b, get)
    on("rollback", carry_over, after, rollback, b, r, get)
    return rollback, (a, b, r)


def carry_over(before, after, a, b, get):
    """What a tab of one build meets on the server of the next one."""
    for path in sorted(a.keys() & b.keys()):
        left, right = a[path], b[path]
        old = left.headers.get("etag")
        if left.body == right.body or not old:
            continue
        require(valid_etag(old) and old.removeprefix("W/") != right.headers.get("etag", "").removeprefix("W/"),
                "reused_validator", path)
        if path in before["assets"]:
            continue
        # Ask again with the ETag that an old tab holds. A wrong 304 would keep the old page alive.
        page = path in documents(after)
        checked = get(after["origin"], path, old, page=page)
        require(checked.status == 200 and checked.mime == right.mime, "old_validator_response", path)
        if page:  # It may hold a value for this one answer, such as a token. But it has to be a page of this build.
            require(checked.body != left.body, "old_validator_response", path)
            named(path, check_document, checked, path, after)
            require(references(checked, path) == references(right, path), "old_validator_response", path)
        else:
            require(checked.body == right.body, "old_validator_response", path)
            named(path, fresh, checked.headers)
    names = versioned(before["assets"], before["build"], after["build"])
    for path, digest in before["assets"].items():
        if path in after["assets"]:
            require(digest == after["assets"][path], "reused_asset_url", path)
        else:
            kept = get(after["origin"], path)
            # Some hosts answer with the page of the app, and status 200, when a file is missing.
            require(kept.status == 200 and kept.mime != "text/html", "previous_asset_missing", path)
            named(path, check_asset, kept, path, digest, path in names)
            b[path] = kept

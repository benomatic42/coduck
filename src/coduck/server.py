"""The review server: a JSON API over the reviews, products, projects and issues of the state repository and the
comments on issues and projects, over the reviewer's pins and over the remote of the state repository, which it pushes
to, and the page."""

from __future__ import annotations

import errno
import json
import logging
import re
import signal
import socket
import socketserver
import sys
import threading
import time
from collections.abc import Callable
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from coduck import (
    actions,
    assets,
    comments,
    common,
    git,
    issues,
    links,
    model,
    pins,
    remote,
    review,
    runs,
    state,
)

LOG = logging.getLogger("coduck")
PAGE = Path(__file__).resolve().parent / "page"
HOSTS = ("localhost", "127.0.0.1")
MAX_BODY = 64 * 1024 * 1024
SEARCH_LENGTH = 200
STATE_PAGES = ("projects", "issues", "products", "inbox", "problems", "held")
ONE_THING_PAGES = ("projects", "issues", "products")
NAMED = issues.KIND_OF | {"reviews": "review"}
IDLE_SECONDS = 30
MOST_CHANGES = 500
LIMITS = f"a change of many things takes changes, a list of 1 to {MOST_CHANGES} changes"
UNKNOWN_CHANGE = "a change is an object that names its thing by kind, issue, project or product, and name, in full, and holds set, with value, or field, with add, remove or move"
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
# The pieces in which a body that is refused unread is taken off the connection, so that none is held whole.
PIECE = 64 * 1024
# Seconds the watch answers from memory while the signal holds, so that a ref moved by hand is seen, rule 423.
FALLBACK = 3


class Failure(Exception):
    """A refusal with its status, its words and what its answer holds besides them."""

    def __init__(self, status: int, reason: str, fields: dict | None = None) -> None:
        super().__init__(reason)
        self.status = status
        self.fields = fields or {}


class Watch:
    """Rules 423 and 424: what GET /api/state/watch answers, the digests and the signal of a change, the part that
    costs git kept for the state folder while the signal and the pusher's stamp hold the values read before them, and
    for FALLBACK seconds at most, so that a poll of a state that did not move starts no git, a setting or a push,
    which move no signal, shows at once, and a ref moved by hand within FALLBACK seconds. The pins' digest is of the
    pins ref, rule 418, kept with the other digests of refs; the digest of the held entries, rule 390, read from the
    log with no git, is read at every poll. The server's threads
    share it under its lock, so that a move read by one poll is read by one git listing."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.kept: tuple[tuple, float, dict] | None = None

    def answer(self) -> dict:
        with self.lock:
            # Read before the digests, so that a write this value misses moved its ref after they were read.
            folder, moved, at = common.repository_dir(), common.signalled(), time.monotonic()
            if self.kept is not None and self.kept[0] == (folder, moved, remote.PUSHER.stamp()) and at - self.kept[1] < FALLBACK:
                return self.kept[2] | {"held": actions.held_digest()}
            told, stamp = remote.PUSHER.digest()
            found = issues.watch() | {"remote": told, "signal": moved}
            self.kept = ((folder, moved, stamp), at, found)
            return found | {"held": actions.held_digest()}


WATCH = Watch()


class Handler(BaseHTTPRequestHandler):
    server_version = "coduck"
    timeout = IDLE_SECONDS

    def do_GET(self) -> None:
        self.respond("GET")

    def do_POST(self) -> None:
        self.respond("POST")

    def do_PUT(self) -> None:
        self.respond("PUT")

    def do_DELETE(self) -> None:
        self.respond("DELETE")

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        pass

    def respond(self, method: str) -> None:
        headers: dict[str, str] = {}
        unread = 0
        parts = path_parts(urlsplit(self.path).path)
        upload = method == "POST" and is_upload(parts)
        guarded = method == "GET" and is_download(parts)
        try:
            length = self.content_length()
            try:
                self.check(method)
            except Failure:
                # A body left unread makes closing the connection reset it under the client, before it reads the refusal.
                if length is not None and length <= MAX_BODY:
                    self.discard(length)
                raise
            remote.PUSHER.shown()
            if length is None:
                raise Failure(400, "a request carries at most one Content-Length, and it is a number")
            if upload and not self.headers.get_all("Content-Length"):
                raise Failure(411, "an upload carries its length in Content-Length")
            if upload and length > assets.LIMIT:
                unread = length if length <= MAX_BODY else 0
                raise Failure(413, assets.too_large(length))
            if length > MAX_BODY:
                raise Failure(413, f"a request body may hold at most {MAX_BODY} bytes")
            data = self.rfile.read(length)
            if len(data) != length:
                raise Failure(400, "the request body is shorter than its Content-Length")
            # Rule 425: each request reads the settings and its refs anew, once.
            with git.operation():
                kind, body, *more = self.route(method, data)
            headers = more[0] if more else {}
            status = 200
            if method != "GET":
                remote.PUSHER.poke()
        except TimeoutError:
            raise
        except Failure as failure:
            status, kind, body = failure.status, "application/json", error(failure)
        except common.Refused as failure:
            status, kind, body = status_of(failure), "application/json", error(failure)
        except Exception as failure:
            LOG.exception("%s %s failed", method, self.path)
            status, kind, body = 500, "application/json", error(failure)
        self.send_response(status)
        self.send_header("Content-Type", headers.pop("Content-Type", kind))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        for name, value in (headers | (dict(assets.GUARDS) if guarded else {})).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)
        if unread:
            # The answer ends at once for the client, which reads to the end of the connection, while the body it may
            # still send is taken off, so that closing resets nothing under a client that reads after it sent.
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.discard(unread)

    def discard(self, length: int) -> None:
        """Takes a body of the length off the connection in pieces, holding none of it, and stops where it ends early."""
        while length > 0:
            piece = self.rfile.read(min(PIECE, length))
            if not piece:
                return
            length -= len(piece)

    def content_length(self) -> int | None:
        """The body's length, or None when the length fields are not one number."""
        lengths = self.headers.get_all("Content-Length") or ["0"]
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            return None
        return int(lengths[0])

    def check(self, method: str) -> None:
        """Rule 9: only pages of this server may reach it, and only they can make a write."""
        port = self.connection.getsockname()[1]
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1 or hosts[0].lower() not in {f"{host}:{port}" for host in HOSTS}:
            raise Failure(403, "the Host header must name this server")
        if method != "GET" and self.headers.get("X-Coduck") != "1":
            raise Failure(403, "a write must carry the header X-Coduck: 1")

    def route(self, method: str, data: bytes) -> tuple[str, bytes] | tuple[str, bytes, dict[str, str]]:
        url = urlsplit(self.path)
        parts = path_parts(url.path)
        match method, parts:
            case "GET", [""]:
                return static(["index.html"])
            case "GET", ["reviews"]:
                return static(["index.html"])
            case "GET", ["reviews", name] if name:
                return static(["index.html"])
            case "GET", ["reviews", name, "blob", *path] if name and path and all(path):
                return static(["index.html"])
            case "GET", ["reviews", name, "thread", thread, *message] if name and thread and len(message) <= 1 and all(k.isascii() and k.isdigit() and len(k) <= 6 for k in message):
                return static(["index.html"])
            case "GET", ["linked"]:
                return static(["index.html"])
            case "GET", [page] if page in STATE_PAGES:
                return static(["index.html"])
            case "GET", [page, name] if page in ONE_THING_PAGES and name:
                return static(["index.html"])
            case "GET", [page, name, "thread", thread, *message] if page in comments.FOLDERS and name and thread and len(message) <= 1 and all(k.isascii() and k.isdigit() and len(k) <= 6 for k in message):
                return static(["index.html"])
            case "GET", ["static", *rest]:
                return static(rest)
            case "GET", [_, *rest] if is_download(parts):
                return attached_file(rest, url.path)
            case "GET", ["api", "reviews"]:
                return reply(review.listing(issues.current()))
            case "GET", ["api", "version"]:
                return reply(review.listing_version())
            case "GET", ["api", "reviews", name]:
                return reply(review.review_view(name, *seen_of(url.query), cat=issues.current()))
            case "GET", ["api", "reviews", name, "news"]:
                seen = seen_of(url.query)
                return reply(review.news_view(review.place_of(name), *seen))
            case "GET", ["api", "reviews", name, "version"]:
                return reply(review.version_view(name))
            case "GET", ["api", "reviews", name, "runtimes"]:
                return reply(runs.runtimes(name))
            case "POST", ["api", "reviews", name, "runs"]:
                runs.RUNS.admit(self.headers.get_all(runs.KEY_HEADER))
                return reply(runs.start(name, json_object(data)))
            case "GET", ["api", "reviews", name, "runs"]:
                runs.RUNS.admit(self.headers.get_all(runs.KEY_HEADER))
                return reply(runs.listed(name))
            case "GET", ["api", "runs", run]:
                runs.RUNS.admit(self.headers.get_all(runs.KEY_HEADER))
                return reply(runs.RUNS.get(run).view())
            case "DELETE", ["api", "runs", run]:
                runs.RUNS.admit(self.headers.get_all(runs.KEY_HEADER))
                return reply(runs.RUNS.get(run).stop())
            case "GET", ["api", "reviews", name, "place"]:
                asked = place_query(url.query)
                return reply(review.place_view(review.place_of(name), *asked))
            case "GET", ["api", "reviews", name, ("file" | "blob") as kind]:
                query = parse_qs(url.query, keep_blank_values=True)
                if any(not value or "\0" in value for values in query.values() for value in values):
                    raise Failure(400, "a query value is empty or holds a NUL")
                paths = query.get("path", [])
                if len(paths) != 1:
                    raise Failure(400, "name one file with ?path=")
                if kind == "blob":
                    path = review.path_of(paths[0])
                    return reply(review.blob_view(review.place_of(name), path))
                at, path = span_of(query), review.path_of(paths[0])
                return reply(review.file_view(review.place_of(name), path, at))
            case "GET", ["api", "linked"]:
                return reply(links.linked_view(linked_query(url.query), issues.current()))
            case "GET", ["api", "reviews", name, "tree"]:
                folder, head = tree_query(url.query)
                return reply(review.tree_view(review.place_of(name), folder, head))
            case "POST", ["api", "reviews", name, "actions"]:
                fields = json_object(data)
                mode = fields.pop("mode", None)
                marked = mark_of(fields)
                if mode not in ("direct", "scratch"):
                    raise Failure(400, "an action's mode is direct or scratch")
                if marked and mode != "direct":
                    raise Failure(400, f"a draft carries no mark {review.NEEDS_INPUT}: a message takes it when it posts at once, in direct mode")
                action = review.action_of(fields)
                place = review.place_of(name)
                if mode == "scratch":
                    return written(review.add_draft(place, state.reviewer(), action))
                return written(review.act(place, state.reviewer(), action["kind"], action, marked))
            case "PUT", ["api", "reviews", name, "drafts", draft]:
                action = review.action_of(json_object(data))
                place = review.place_of(name)
                return written(review.change_draft(place, state.reviewer(), draft, action))
            case "DELETE", ["api", "reviews", name, "drafts", draft]:
                review.drop_draft(review.place_of(name), draft)
                return written({})
            case "POST", ["api", "reviews", name, "post"]:
                fields = json_object(data)
                verdict, summary, marked, shown = fields.pop("verdict", None), fields.pop("summary", None), mark_of(fields), fields.pop("showed", None)
                if fields or verdict not in review.VERDICTS:
                    raise Failure(400, "Post all takes a verdict, approve or comment, an optional summary and, with comment, an optional needsInput")
                summary = None if summary is None else review.text_of(summary, "summary")
                place = review.place_of(name)
                return written(review.post_all(place, state.reviewer(), verdict, summary, marked, showed_of(shown) if verdict == "approve" else None))
            case "POST", ["api", "reviews", name, "done"]:
                if json_object(data):
                    raise Failure(400, "done takes nothing; where the work landed goes into a note")
                place = review.place_of(name)
                return written(review.done(place, state.reviewer()))
            case "POST", ["api", "reviews", name, "notes"]:
                text = note_of(data)
                place = review.place_of(name)
                return written(review.add_note(place, state.reviewer(), text))
            case "PUT", ["api", "reviews", name, "notes", note]:
                text = note_of(data)
                place = review.place_of(name)
                return written(review.change_note(place, state.reviewer(), note, text))
            case "DELETE", ["api", "reviews", name, "notes", note]:
                place = review.place_of(name)
                return written(review.remove_note(place, state.reviewer(), note))
            case "POST", ["api", "reviews", name, "specs"]:
                fields = review.spec_of(json_object(data))
                place = review.place_of(name)
                return written(review.add_spec(place, state.reviewer(), fields))
            case "PUT", ["api", "reviews", name, "specs", spec]:
                fields = review.spec_of(json_object(data))
                place = review.place_of(name)
                return written(review.change_spec(place, state.reviewer(), spec, fields))
            case "DELETE", ["api", "reviews", name, "specs", spec]:
                place = review.place_of(name)
                return written(review.remove_spec(place, state.reviewer(), spec))
            case "POST", ["api", "reviews", name, "base"]:
                fields = json_object(data)
                if set(fields) != {"base"}:
                    raise Failure(400, "a change of base takes the base, the short or full name of a branch")
                base = review.text_of(fields["base"], "base")
                if not base or "\0" in base:
                    raise Failure(400, "the base is the short or full name of a branch")
                place = review.place_of(name)
                return written(review.change_base(place, state.reviewer(), base))
            case "POST", ["api", "reviews", name, "head"]:
                place = review.place_of(name)
                return written(review.record_head(place, state.reviewer(), head_over(json_object(data))))
            case "PUT", ["api", "reviews", name, "product"]:
                product = product_of(json_object(data))
                place = review.place_of(name)
                return written(review.change_product(place, state.reviewer(), product, issues.current()))
            case "POST", ["api", "reviews", name, "labels"]:
                add, remove = labels_of(json_object(data))
                place = review.place_of(name)
                return written(review.change_labels(place, state.reviewer(), add, remove))
            case "GET", ["api", "state", "version"]:
                return reply({"version": state.main_version()})
            case "GET", ["api", "state", "watch"]:
                return reply(WATCH.answer())
            case "GET", ["api", "remote"]:
                return reply(remote.PUSHER.view())
            case "PUT", ["api", "remote"]:
                fields = json_object(data)
                if set(fields) != {"url"} or not isinstance(fields["url"], str):
                    raise Failure(400, "a remote is set with its URL alone, as text in the field url")
                return reply(remote.PUSHER.set(fields["url"]))
            case "DELETE", ["api", "remote"]:
                return reply(remote.PUSHER.remove())
            case "POST", ["api", "remote", "push"]:
                if json_object(data):
                    raise Failure(400, "Try again takes nothing")
                return reply(remote.PUSHER.again())
            case "GET", ["api", "held"]:
                return reply(actions.held_view())
            case "POST", ["api", "held", held]:
                if json_object(data):
                    raise Failure(400, "Try again takes nothing but the id of the held action, in its address")
                return written({"landed": actions.retry(held)["id"]})
            case "DELETE", ["api", "held", held]:
                return written({"dropped": actions.drop(held)["id"]})
            case "POST", ["api", "held", held, "drafts"]:
                if json_object(data):
                    raise Failure(400, "Back to drafts takes nothing but the id of the held Post all, in its address")
                return written(review.drafts_back(held))
            case "GET", ["api", "state"]:
                return reply(state_view())
            case "GET", ["api", "problems"]:
                return reply(issues.problems_view(issues.current()))
            case "GET", ["api", "feed"]:
                return reply(issues.feed(issues.current(), *pins.told()))
            case "GET", ["api", "search"]:
                query = search_query(url.query)
                return reply(issues.search(issues.current(), query))
            case "GET", ["api", "names", folder, text] if folder in NAMED:
                return reply(named(NAMED[folder], text))
            case "GET", ["api", "loops"]:
                cat = issues.current()
                return reply({"version": cat.main_version} | issues.loops(cat))
            case "GET", ["api", "pins"]:
                return reply({"pins": pins.read()})
            case "GET", ["api", "pins", "views"]:
                return reply({"views": pins.views()})
            case "POST", ["api", "pins", "views"]:
                fields = json_object(data)
                if set(fields) != {"name", "page", "query"}:
                    raise Failure(400, "a pin of a view takes its name, its page and its query")
                return written(pins.pin_view(state.reviewer(), fields["name"], fields["page"], fields["query"]))
            case "PUT", ["api", "pins", "views", name]:
                fields = json_object(data)
                if set(fields) != {"name"}:
                    raise Failure(400, "a rename of a view takes its new name")
                return written(pins.rename_view(state.reviewer(), name, fields["name"]))
            case "DELETE", ["api", "pins", "views", name]:
                return written(pins.unpin_view(state.reviewer(), name))
            case "GET", ["api", "pins", "stars"]:
                return reply({"stars": pins.stars()})
            case "PUT", ["api", "pins", "stars", folder, name] if folder in pins.STARRED:
                if json_object(data):
                    raise Failure(400, "a star takes nothing but the kind and the name of what it marks, in its address")
                issues.found_reference(issues.current(), pins.STARRED[folder], name)
                return written(pins.star(state.reviewer(), folder, name))
            case "DELETE", ["api", "pins", "stars", folder, name] if folder in pins.STARRED:
                return written(pins.unstar(state.reviewer(), folder, name))
            case "PUT", ["api", "pins", name]:
                if json_object(data):
                    raise Failure(400, "a pin takes nothing but the name of its project, in its address")
                issues.found_thing(issues.current(), "project", name)
                return written(pins.pin(state.reviewer(), name))
            case "DELETE", ["api", "pins", name]:
                return written(pins.unpin(state.reviewer(), name))
            case "POST", [_, folder, name, _] if is_upload(parts):
                kind = assets.OWNERS[folder]
                given = upload_name(url.query)
                issues.found_owner(issues.current(), kind, name)
                return written(assets.attach(state.reviewer(), kind, name, given, data, self.headers.get("Content-Type")))
            case "POST", ["api", "changes"]:
                return written(changed_many(json_object(data)))
            case "GET", ["api", "comments"]:
                return reply(comments.summary(issues.current()))
            case "GET", ["api", folder, name, "comments"] if folder in comments.FOLDERS:
                try:
                    return reply(comments.view(comments.FOLDERS[folder], name, issues.current()))
                except comments.Unreadable as refused:
                    raise Failure(409, str(refused), {"digest": refused.digest}) from None
            case "POST", ["api", folder, name, "comments"] if folder in comments.FOLDERS:
                action = comments.action_of(json_object(data))
                # Rule 606: the page starts the mirrored thread, and brings in nothing of what the twin holds.
                if action["kind"] in comments.BROUGHT:
                    raise common.Malformed(f"a request writes no {action['kind']} action on comments: it brings in what the twin of an issue holds")
                return written(comments.act(state.reviewer(), comments.FOLDERS[folder], name, action, issues.current()))
            case "GET", ["api", folder] if folder in issues.KIND_OF:
                return reply(issues.listing(issues.KIND_OF[folder], issues.current()))
            case "GET", ["api", folder, name] if folder in issues.KIND_OF:
                return view_reply(issues.KIND_OF[folder], name)
            case "POST", ["api", folder] if folder in issues.KIND_OF:
                return written(created(issues.KIND_OF[folder], json_object(data)))
            case "PUT", ["api", folder, name, field] if folder in issues.KIND_OF and field in issues.SETS[issues.KIND_OF[folder]]:
                return written(changed_value(issues.KIND_OF[folder], name, field, json_object(data)))
            case "POST", ["api", folder, name, field] if folder in issues.KIND_OF and field in issues.LISTS[issues.KIND_OF[folder]]:
                return written(changed_list(issues.KIND_OF[folder], name, field, json_object(data)))
        raise Failure(404, f"nothing at {method} {url.path}")


def path_parts(path: str) -> list[str]:
    """The segments of an address's path, each decoded after the path is split at its slashes, as every route reads
    them, so that an encoded slash stays inside its segment."""
    return [unquote(part) for part in path.split("/")[1:]]


def is_upload(parts: list[str]) -> bool:
    """Rule 290: whether a POST to the path of the decoded parts is an upload of a file to attach, which respond knows
    before it reads the body, and the route by the same test."""
    return len(parts) == 4 and parts[0] == "api" and parts[1] in assets.OWNERS and parts[3] == "assets"


def is_download(parts: list[str]) -> bool:
    """Rules 293 and 294: whether a GET of the path of the decoded parts is the download of a file attached, whose
    every answer carries assets.GUARDS, which respond adds and the route serves by the same test, however the
    address is encoded."""
    return parts[:1] == [assets.ROOT]


def upload_name(query: str) -> str | None:
    """Rule 289: the name an upload gives its file, name in its query at most once, None where it gives none."""
    found = parse_qs(query, keep_blank_values=True)
    if not set(found) <= {"name"} or len(found.get("name", [])) > 1 or any("\0" in value for value in found.get("name", [])):
        raise Failure(400, "an upload names its file with name, at most once, and takes nothing else in its query")
    return found.get("name", [None])[0]


def attached_file(segments: list[str], asked: str) -> tuple[str, bytes, dict[str, str]]:
    """Rules 293, 294 and 296: the plain file at exactly the path of main that the address names, with the headers of
    its type; nothing at an address of another shape, and no file where main holds no plain file there."""
    path = assets.served(segments)
    if path is None:
        raise Failure(404, f"nothing at GET {asked}")
    data = assets.read_served(path)
    if data is None:
        raise Failure(404, f"no file {path} on main")
    headers = assets.download_headers(segments[-1])
    return headers.pop("Content-Type"), data, headers


def product_of(fields: dict) -> str:
    """Rule 118: the product a change of a review's product takes, its value, the name of a product in full, which
    the change refuses where it names none."""
    if set(fields) != {"value"} or not isinstance(fields["value"], str):
        raise Failure(400, "a change of the product of a review takes its value, the name of a product in full")
    return fields["value"]


def labels_of(fields: dict) -> tuple[list[str], list[str]]:
    """Rule 119: the labels a change of a review's labels adds and those it takes out, add and remove, each a list of
    labels, one of them at least."""
    if not fields or set(fields) - {"add", "remove"} or not all(texts(value) for value in fields.values()):
        raise Failure(400, "a change of the labels of a review takes add, remove or both, each a list of labels")
    return fields.get("add", []), fields.get("remove", [])


def linked_query(query: str) -> str:
    """Rule 155: the one address a read of a linked file names, url, given once."""
    found = parse_qs(query, keep_blank_values=True)
    if any(not value or "\0" in value for values in found.values() for value in values):
        raise Failure(400, "a query value is empty or holds a NUL")
    if set(found) != {"url"} or len(found["url"]) != 1:
        raise Failure(400, "name one address with ?url=")
    return found["url"][0]


def tree_query(query: str) -> tuple[str | None, str | None]:
    """Rule 131: the folder and the head a read of the tree names, path and head, each at most once and each None
    where it is left out; the head by its full id."""
    found = parse_qs(query, keep_blank_values=True)
    if any(not value or "\0" in value for values in found.values() for value in values):
        raise Failure(400, "a query value is empty or holds a NUL")
    if not set(found) <= {"path", "head"} or any(len(values) != 1 for values in found.values()):
        raise Failure(400, "the tree takes path and head, each at most once")
    head = found.get("head", [None])[0]
    if head is not None and not COMMIT.fullmatch(head):
        raise Failure(400, "head names a commit by its full id")
    folder = found.get("path", [None])[0]
    return (None if folder is None else review.path_of(folder)), head


def span_of(query: dict[str, list[str]]) -> review.Span | None:
    """The merge base and head a page read the review at, so that its file views match that reading."""
    if "mergeBase" not in query and "head" not in query:
        return None
    start, head = query.get("mergeBase", []), query.get("head", [])
    if len(start) != 1 or len(head) != 1 or not all(COMMIT.fullmatch(sha) for sha in start + head):
        raise Failure(400, "name a commit each with mergeBase= and head=")
    return review.Span(start[0], head[0])


def seen_of(query: str) -> tuple[str | None, str | None]:
    """The version and the head of a review that a page last showed, each None when the page names none: a version
    by an action id or a commit's id, rule 352, and a head by a commit's id."""
    found = parse_qs(query, keep_blank_values=True)
    seen = []
    for name, form, words in (("seenVersion", common.VERSION, "one version, as a view gives it"), ("seenHead", COMMIT, "one commit by its full id")):
        given = found.get(name, [])
        if len(given) > 1 or not all(form.fullmatch(value) for value in given):
            raise Failure(400, f"{name} names {words}")
        seen.append(given[0] if given else None)
    return seen[0], seen[1]


def place_query(query: str) -> tuple[dict, str, review.Span]:
    """The anchor a request for a place names in its query and the state it asks about, rules 62, 352 and 353: path,
    side, startLine, endLine and commit for a file, side, startLine, endLine and blob for the description, and the
    version, head and merge base the page read, head and mergeBase empty where the review has none; each field once."""
    found = parse_qs(query, keep_blank_values=True)
    if not set(found) <= {"path", "side", "startLine", "endLine", "commit", "blob", "head", "mergeBase", "version"} or any(len(values) != 1 for values in found.values()):
        raise Failure(400, "name an anchor with path on a file, side, startLine, endLine and commit, or blob on the description, and the state with head, mergeBase and version, each once")
    head, start, version = (found.pop(name, [None])[0] for name in ("head", "mergeBase", "version"))
    if head is None or start is None or version is None or not common.VERSION.fullmatch(version) or not all(sha == "" or COMMIT.fullmatch(sha) for sha in (head, start)):
        raise Failure(400, "name the state asked about with head, mergeBase and version, as the view gives them, head and mergeBase empty for none")
    fields: dict[str, object] = {name: values[0] for name, values in found.items()}
    for name in ("startLine", "endLine"):
        value = fields.get(name)
        # A number of more digits names no line of any text, and thousands of them are more than int() reads.
        if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 9:
            fields[name] = int(value)
    return review.anchor_of(fields), version, review.Span(start or None, head or None)


def mark_of(fields: dict) -> bool:
    """Whether a write asks for the mark needs input, rule 85, taken out of its fields: needsInput, true or false, and
    false when it is not there."""
    marked = fields.pop("needsInput", False)
    if not isinstance(marked, bool):
        raise Failure(400, "needsInput is true or false")
    return marked


def note_of(data: bytes) -> str:
    """The text of a note that a request to write one carries, rule 56."""
    fields = json_object(data)
    if set(fields) != {"text"}:
        raise Failure(400, "a note takes its text, Markdown")
    return review.note_text(fields["text"])


def head_over(fields: dict) -> dict:
    """Rules 354 and 356: what a request to record the head is made over, the recorded span and the base the page
    showed: the head and the merge base, each a commit or null, the base, a branch name, and for a remote's branch
    baseRemote, the remote's URL, left out or null for a local branch."""
    over = fields.get("over")
    commits = isinstance(over, dict) and all(over.get(key) is None or (isinstance(over[key], str) and common.COMMIT.fullmatch(over[key])) for key in ("head", "mergeBase"))
    shape = isinstance(over, dict) and set(over) - {"baseRemote"} == {"head", "mergeBase", "base"} and isinstance(over["base"], str) and isinstance(over.get("baseRemote", ""), str | None)
    if set(fields) != {"over"} or not isinstance(over, dict) or not shape or not commits:
        raise Failure(400, "recording the head takes over: the recorded head and merge base, each a commit or null, the base and, for a remote's branch, baseRemote, as the page showed them")
    return over


# Rule 370: the four values the page showed that an approval is made over.
SHOWED = ("description", "head", "base", "marks")


def showed_of(shown: object) -> dict:
    """Rules 356, 370 and 373: what an approval is made over, the values the page showed of the review: description,
    the id git gives the description's text, head, the recorded head, a commit or null, base, the base's name, with
    baseRemote, the URL of its remote, for a remote's branch, and marks, the number of marks needs input in the
    conversation. An approval that does not send all four, as a page loaded before them sends it, is refused in the
    words of rule 373: nothing fills them in from what the review holds now."""
    if not isinstance(shown, dict) or not set(SHOWED) <= set(shown):
        raise common.Malformed(model.said("old page"))
    commits = all(shown[key] is None or (isinstance(shown[key], str) and common.COMMIT.fullmatch(shown[key])) for key in ("description", "head"))
    shape = set(shown) <= {*SHOWED, "baseRemote"} and isinstance(shown["base"], str) and isinstance(shown.get("baseRemote"), str | None)
    if not commits or not shape or type(shown["marks"]) is not int or shown["marks"] < 0:
        raise Failure(400, "showed is what the page showed: description, the blob of the description, head, the recorded head, a commit or null, base and, for a remote's branch, baseRemote, and marks, the number of marks needs input")
    return dict(shown)


# What a new product, project or issue takes through the API: the fields it needs, the texts it may have besides,
# and its lists of texts.
NEW = {
    "product": (("title",), ("text", "origin"), ("labels",)),
    "project": (("product", "title"), ("text",), ("labels",)),
    "issue": (("title",), ("text", "product", "state"), ("labels", "projects", "parents")),
}


def texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def view_reply(kind: str, name: str) -> tuple[str, bytes]:
    """Rule 96: the view of one thing, refused in words where its board nests deeper than JSON is written."""
    found = issues.one(kind, name, issues.current())
    try:
        return reply(found)
    except RecursionError:
        raise common.Refused(f"the board of {kind} {name} nests deeper than the server writes JSON") from None


def state_view() -> dict:
    """Rules 96 and 407: the state repository as a whole: the commit main points at, its name on this machine, the one
    the server serves for its life, where it is, its format and how many problems it holds; and rule 570, the release
    of CoDuck the server runs, as coduck version prints it without the word, null where it runs from its source."""
    cat = issues.current()
    return {"version": cat.main_version, "name": common.current(), "path": str(state.path()), "format": state.FORMAT, "problems": len(cat.problems), "release": common.package_version()}


def search_query(query: str) -> str:
    """The words a search asks for, given once as q: more than space, at most SEARCH_LENGTH characters and no NUL."""
    found = parse_qs(query, keep_blank_values=True)
    given = found.get("q", [])
    if set(found) != {"q"} or len(given) != 1 or not given[0].split() or len(given[0]) > SEARCH_LENGTH or "\0" in given[0]:
        raise Failure(400, f"a search takes one q of words, at most {SEARCH_LENGTH} characters and no NUL")
    return given[0]


def created(kind: str, fields: dict) -> dict:
    """Rule 96: a new product, project or issue from the fields of its shape, written as the reviewer, with every
    check of the command; a name in it is taken in full."""
    needed, scalars, lists = NEW[kind]
    if not set(needed) <= set(fields) <= {*needed, *scalars, *lists}:
        raise common.Malformed(f"a new {kind} takes {issues.joined(needed)}, and may take {issues.joined([*scalars, *lists])}")
    for key in (*needed, *scalars):
        if key in fields and not isinstance(fields[key], str):
            raise common.Malformed(f"the {key} of a new {kind} is text")
    for key in lists:
        if key in fields and not texts(fields[key]):
            raise common.Malformed(f"the {key} of a new {kind} are a list of texts")
    by, text, labels = state.reviewer(), fields.get("text", ""), fields.get("labels", ())
    if kind == "product":
        return issues.create_product(by, fields["title"], text, fields.get("origin"), labels)
    if kind == "project":
        return issues.create_project(by, fields["product"], fields["title"], text, labels)
    return issues.create_issue(by, fields["title"], text, fields.get("product"), fields.get("state"), labels, fields.get("projects", ()), fields.get("parents", ()))


def changed_value(kind: str, name: str, field: str, fields: dict) -> dict:
    """Rules 96, 391 and 589: one value of a thing set, its title, state, product, origin or text, or the twin or the
    milestone of an issue, as the reviewer; null takes away the origin of a product and the twin of an issue, and no
    other value. Each may name the value it was made over, as the view gave it, and is refused when the thing holds
    another by then, a text merged by lines where it can be."""
    value, over = value_of(kind, field, fields)
    by = state.reviewer()
    return state.write(by, value_change(kind, name, field, value, over))


def value_of(kind: str, field: str, fields: dict) -> tuple[str | None, str | None]:
    """Rules 96, 391 and 589: what a change of one value of a thing takes from the fields of its request: the value,
    text, or null for a value that a user can take away (issues.EMPTIED_BY_USERS, the origin of a product and the
    twin of an issue), and the value it was made over, None where it names none."""
    overs = "over" in fields
    over = fields.pop("over") if overs else None
    value = fields.get("value")
    emptied = field in issues.EMPTIED_BY_USERS[kind]
    if set(fields) != {"value"} or not (isinstance(value, str) or (value is None and emptied)):
        raise common.Malformed(f"a change of the {field} of {issues.ARTICLE[kind]} takes its value, text" + (", or null to take it away" if emptied else ""))
    if overs and not isinstance(over, str):
        raise common.Malformed(f"over is the {field} the change was made over, as text")
    return value, over


def value_change(kind: str, name: str, field: str, value: str | None, over: str | None) -> state.Change:
    """Rule 92: the change of one value of a thing, or of its text, refused before it is made when the value is none
    the field takes."""
    if field == "text":
        return issues.set_text_change(kind, name, value or "", over=over)
    return issues.set_value_change(kind, name, field, value, over)


def changed_list(kind: str, name: str, field: str, fields: dict) -> dict:
    """Rule 96: items added to a list of a thing, taken out or moved, as the reviewer; before places an item of an
    ordered list, and every name is taken in full. A change may name the list it was made over, as the view gave
    it, and is refused when the thing holds another by then. Answers the list before and after."""
    action, given, before, over = list_of(kind, field, fields)
    by = state.reviewer()
    return state.write(by, list_change(kind, name, field, action, given, before, over))


def list_of(kind: str, field: str, fields: dict) -> tuple[str, list[str] | str, str | None, list[str] | None]:
    """Rule 96: what a change of a list of a thing takes from the fields of its request: its action, add, remove or
    move, the items it adds or takes out or the item it moves, the item before which it places them in an ordered
    list, and the list it was made over, as the view gave it, each None where it names none."""
    ordered = field in issues.ORDERED
    how = "add, a list of items, or move, an item, either with before, an item it holds; or remove, a list of items" if ordered else "add or remove, a list of items"
    refused = common.Malformed(f"a change of the {field} of {issues.ARTICLE[kind]} takes {how}")
    actions = [key for key in ("add", "remove", "move") if key in fields]
    if len(actions) != 1:
        raise refused
    action = actions[0]
    given, before, over = fields[action], fields.get("before"), fields.get("over")
    placed = action != "remove" and ordered
    if set(fields) - {action, "over", *(["before"] if placed else [])} or (action == "move" and not ordered):
        raise refused
    if not (isinstance(given, str) if action == "move" else texts(given)) or ("before" in fields and not isinstance(before, str)):
        raise refused
    if "over" in fields and not texts(over):
        raise common.Malformed(f"over is the {field} the change was made over, as a list of items")
    return action, given, before, over


def list_change(kind: str, name: str, field: str, action: str, given: list[str] | str, before: str | None, over: list[str] | None) -> state.Change:
    """Rule 92: the change of a list of a thing, refused before it is made when an item is none the list takes."""
    if action == "add":
        return issues.add_items_change(kind, name, field, given, before, over)
    if action == "remove":
        return issues.remove_items_change(kind, name, field, given, over)
    assert isinstance(given, str)
    return issues.move_item_change(kind, name, field, given, before, over)


def changed_many(fields: dict) -> dict:
    """Rule 96: a change of many things, as the reviewer: one commit on main of the changes in their order, each made
    of what the ones before it made, or none at all when one of them is refused. A change is what a single write of a
    value or a list takes, with its thing named by kind and name: set and the value as PUT takes them at the address
    of the field, or field and what POST takes there; all of them of one action, set, add, remove or move. The shape
    of every change is checked first, then that they are of one action, then the name the server writes under, then
    the values of every change, and only then is main read. A refusal that one change causes names its place among
    them, counted from 0, and its thing.
    Answers the version and the result of each change as its single write answers it, with whether it wrote."""
    changes = fields.get("changes")
    if set(fields) != {"changes"} or not isinstance(changes, list) or not 1 <= len(changes) <= MOST_CHANGES:
        raise Failure(400, LIMITS)
    shaped = [change_of(at, change) for at, change in enumerate(changes)]
    if len({action for action, *_ in shaped}) > 1:
        raise Failure(400, "a change of many things is one action")
    by = state.reviewer()
    made = []
    for at, (_, kind, name, change) in enumerate(shaped):
        try:
            made.append(placed(at, kind, name, change()))
        except common.Refused as refusal:
            raise refused_in(at, kind, name, refusal) from refusal
    return state.write_many(by, made, batch=True)


def change_of(at: int, change: object) -> tuple[str, str, str, Callable[[], state.Change]]:
    """Rule 96: the change at a place among many, its shape checked: its action, the kind and the name of its thing,
    and what makes the change, which checks its values when it is called."""
    if not isinstance(change, dict) or change.get("kind") not in issues.KINDS or not isinstance(change.get("name"), str):
        raise Failure(400, UNKNOWN_CHANGE, {"change": at})
    kind, name = change["kind"], change["name"]
    try:
        if "set" in change:
            field = change["set"]
            if field not in issues.SETS[kind]:
                raise common.Malformed(f"set names a value of {issues.ARTICLE[kind]}: its {issues.joined(issues.SETS[kind], 'or')}")
            value, over = value_of(kind, field, rest_of(change, "set"))
            return "set", kind, name, partial(value_change, kind, name, field, value, over)
        if "field" not in change:
            raise common.Malformed(UNKNOWN_CHANGE)
        field = change["field"]
        if field not in issues.LISTS[kind]:
            raise common.Malformed(f"field names a list of {issues.ARTICLE[kind]}: its {issues.joined(issues.LISTS[kind], 'or')}")
        action, given, before, over = list_of(kind, field, rest_of(change, "field"))
        return action, kind, name, partial(list_change, kind, name, field, action, given, before, over)
    except common.Refused as refusal:
        raise refused_in(at, kind, name, refusal) from refusal


def rest_of(change: dict, key: str) -> dict:
    """The fields of a change that its single write takes in its request: all but its thing and its field."""
    return {field: value for field, value in change.items() if field not in ("kind", "name", key)}


def placed(at: int, kind: str, name: str, change: state.Change) -> state.Change:
    """The change at a place among many, whose refusal names that place and its thing."""

    def made(snapshot: state.Snapshot) -> state.Made | None:
        try:
            return change(snapshot)
        except common.Refused as refusal:
            raise refused_in(at, kind, name, refusal) from refusal

    return made


def refused_in(at: int, kind: str, name: str, refusal: common.Refused) -> Failure:
    """Rule 96: the refusal of the change at a place among many, with the status and all the refusal holds, and its
    words after the kind and the name of the change's thing."""
    return Failure(status_of(refusal), f"{kind} {name}: {refusal}", told(refusal) | {"change": at})


def status_of(refusal: common.Refused) -> int:
    """The status a refusal answers: 403 for a request about runs without the key, 404 where there is nothing, 400
    for a request that is malformed, and 409 for every other."""
    if isinstance(refusal, runs.Locked):
        return 403
    if isinstance(refusal, common.NotFound):
        return 404
    return 400 if isinstance(refusal, common.Malformed) else 409


def json_object(data: bytes) -> dict:
    try:
        found = json.loads(data)
    except (ValueError, RecursionError):
        found = None
    if not isinstance(found, dict):
        raise Failure(400, "the request body must be a JSON object")
    return found


def error(failure: Exception) -> bytes:
    """A refusal in its words, with what it holds besides."""
    return json.dumps({"error": str(failure)} | told(failure)).encode()


def told(failure: Exception) -> dict[str, object]:
    """What a refusal holds besides its words: what a Failure holds, the names a short form fits when it fits
    several, and the value a thing holds when a save was made over another, with the merged text and git's markers
    where the merge of a text conflicts, rule 371."""
    found: dict[str, object] = {}
    if isinstance(failure, Failure):
        found |= failure.fields
    if isinstance(failure, issues.Ambiguous):
        found["names"] = failure.names
    if isinstance(failure, issues.Stale):
        found["value"] = failure.value
        if failure.conflict is not None:
            found["conflict"] = failure.conflict
    if isinstance(failure, review.Conflict) and failure.draft is not None:
        found["draft"] = failure.draft
    return found


def named(kind: str, given: str) -> dict:
    """Rules 95 and 116: the name a short form names, of a product, a project, an issue or a review, as the command
    finds it; where it names nothing, the refusal holds the one name it may have meant by the rule of a reference's
    hint, when there is one."""
    cat = issues.current()
    try:
        return {"name": issues.lookup(cat, kind, given)}
    except common.NotFound as missing:
        hint = issues.hinted(issues.names_of(cat, kind), given)
        raise Failure(404, str(missing), {} if hint is None else {"hint": hint}) from None


def reply(data: object) -> tuple[str, bytes]:
    return "application/json", json.dumps(data).encode()


def written(data: dict) -> tuple[str, bytes]:
    """Rule 421: the answer of a write of a ref, the drafts or the pins, beside what it answers, with the value the
    signal of a change holds once the write is made."""
    return reply(data | {"signal": common.signalled()})


def static(parts: list[str]) -> tuple[str, bytes]:
    try:
        path = PAGE.joinpath(*parts).resolve()
    except ValueError:
        path = PAGE
    if not path.is_relative_to(PAGE) or not path.is_file():
        raise Failure(404, f"no page file {'/'.join(parts)}")
    return TYPES.get(path.suffix, "application/octet-stream"), path.read_bytes()


class Listener(ThreadingHTTPServer):
    # macOS refuses a connection beyond the queue, where Linux makes it wait, and a page opens many at once.
    request_queue_size = socket.SOMAXCONN

    def server_bind(self) -> None:
        # HTTPServer names itself by a reverse lookup of its address, which a slow resolver holds for many seconds.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.socket.getsockname()[1]


def interrupted(number: int, frame: object) -> None:
    raise KeyboardInterrupt


def serve(port: int) -> None:
    """Serves until interrupted or asked to end, and pushes the state repository to its remote meanwhile, rule 112;
    either way a push in flight and the runs still going are stopped first, rule 74, since a push and a run's
    processes sit in groups or scopes of their own that ending the server's own processes does not reach."""
    runs.RUNS.begin()
    signal.signal(signal.SIGTERM, interrupted)
    try:
        try:
            httpd = Listener(("127.0.0.1", port), Handler)
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
            raise common.Refused(f"port {port} is in use; start the server on another with coduck server run -p PORT") from None
        httpd.daemon_threads = True
        print(f"listening on http://127.0.0.1:{httpd.server_port}/", flush=True)
        try:
            remote.PUSHER.begin()
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("stopped", file=sys.stderr)
        finally:
            httpd.server_close()
    finally:
        remote.PUSHER.end()
        runs.RUNS.end()

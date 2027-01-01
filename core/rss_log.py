# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Persistent, user-facing RSS activity log (GUI-free, stdlib only).

This is the history beside the current-state "Feeds with Errors" view: it
records what happened during OPML imports and feed refreshes (and, in
future, full-text recovery) so a failure is still explainable after the
moment it happened. It is deliberately NOT the debug file log: entries are
sanitized before they ever reach disk, bounded in count and age, and safe
to show, copy, and export.

Hard privacy rule: credentials never persist here. Feed URLs lose their
userinfo, fragment, and sensitive/signed query parameters; free-text
messages get the same treatment for URLs and ``key=value`` secrets embedded
in exception text. Recording never raises into application code.
"""

import json
import os
import re
import threading
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

MAX_ENTRIES = 500
MAX_AGE_DAYS = 30
LOG_FILENAME = "rss_log.json"

MAX_TITLE_LEN = 200
MAX_URL_LEN = 1000
MAX_MESSAGE_LEN = 1000

CATEGORY_IMPORT = "import"
CATEGORY_FETCH = "fetch"
CATEGORY_FULLTEXT = "full-text"
CATEGORIES = (CATEGORY_IMPORT, CATEGORY_FETCH, CATEGORY_FULLTEXT)

LEVEL_INFO = "info"
LEVEL_ERROR = "error"
LEVELS = (LEVEL_INFO, LEVEL_ERROR)

# Translatable log-message templates (issue #174). Fixed log sentences are
# stored as a ``msg_key`` (the English template below) plus ``msg_params``,
# never as a finished English sentence, so an entry is rendered in whatever
# language is active when it is shown -- including entries recorded before
# a language change. The stored ``message`` stays the English rendering as
# a fallback for old readers. Free-text reasons (exception text) travel in
# ``msg_params`` and stay untranslated, like any other reason string.
MSG_IMPORTED = "Imported."
MSG_OPML_READ_ERROR = "Could not read the OPML file: {reason}"
MSG_OPML_READ_ENCODING = "Could not read the OPML file with a supported encoding."
MSG_OPML_NO_BODY = "The OPML file has no body element, so no feeds could be imported."
MSG_OPML_IMPORT_FAILED = "The OPML import failed: {reason}"
MSG_PROVIDER_REJECTED = "The provider rejected this feed (no reason reported)."
MSG_ALREADY_PRESENT = "Already present; skipped."
MSG_IMPORT_COMPLETE_TOTAL = (
    "Import complete: {imported} imported, {failed} failed "
    "out of {total} feeds in the OPML file."
)
MSG_IMPORT_COMPLETE_SKIPPED = (
    "Import complete: {imported} imported, {failed} failed, "
    "{skipped} already present."
)
MSG_MINIFLUX_PREPARE_ERROR = (
    "Could not prepare the OPML file for the Miniflux bulk import: {reason}"
)
MSG_MINIFLUX_ACCEPTED = (
    "Miniflux accepted the bulk OPML import ({count} feed outlines sent). "
    "The server does not report per-feed results, so individual feeds "
    "were not confirmed or denied."
)
MSG_MINIFLUX_REJECTED_HTTP = (
    "Miniflux rejected the bulk OPML import (HTTP {status}). "
    "{count} feed outlines were sent; the server reported no per-feed results."
)
MSG_MINIFLUX_REJECTED_NO_RESPONSE = (
    "Miniflux rejected the bulk OPML import (no response). "
    "{count} feed outlines were sent; the server reported no per-feed results."
)
MESSAGE_TEMPLATES = (
    MSG_IMPORTED, MSG_OPML_READ_ERROR, MSG_OPML_READ_ENCODING, MSG_OPML_NO_BODY,
    MSG_OPML_IMPORT_FAILED, MSG_PROVIDER_REJECTED, MSG_ALREADY_PRESENT,
    MSG_IMPORT_COMPLETE_TOTAL, MSG_IMPORT_COMPLETE_SKIPPED,
    MSG_MINIFLUX_PREPARE_ERROR, MSG_MINIFLUX_ACCEPTED,
    MSG_MINIFLUX_REJECTED_HTTP, MSG_MINIFLUX_REJECTED_NO_RESPONSE,
)


def _(text):  # noqa: A001 - gettext-noop marker for tools/extract_strings.py
    """Identity gettext marker, same pattern as core.announcements.

    core.rss_log stays free of a live gettext import at module load; the
    real translation happens in render_message() at display time. Listing
    every template through this no-op records the msgids in
    locale/blindrss.pot so translators can localize the RSS Log.
    """
    return text


# Translation anchors -- rendered via real gettext in render_message().
# Named explicitly (not a loop over MESSAGE_TEMPLATES) so
# tools/extract_strings.py can resolve each constant into the POT.
_POT_ANCHORS = (
    _(MSG_IMPORTED), _(MSG_OPML_READ_ERROR), _(MSG_OPML_READ_ENCODING),
    _(MSG_OPML_NO_BODY), _(MSG_OPML_IMPORT_FAILED), _(MSG_PROVIDER_REJECTED),
    _(MSG_ALREADY_PRESENT), _(MSG_IMPORT_COMPLETE_TOTAL),
    _(MSG_IMPORT_COMPLETE_SKIPPED), _(MSG_MINIFLUX_PREPARE_ERROR),
    _(MSG_MINIFLUX_ACCEPTED), _(MSG_MINIFLUX_REJECTED_HTTP),
    _(MSG_MINIFLUX_REJECTED_NO_RESPONSE),
)

# Query-parameter names (compared lower-cased, separators kept) that carry
# credentials or signatures and must never be persisted. Matching is broad
# on purpose: a dropped ordinary parameter costs nothing, a kept secret
# costs the user.
_SENSITIVE_EXACT = frozenset({
    "token", "access_token", "accesstoken", "refresh_token", "refreshtoken",
    "api_key", "apikey", "api-key", "key", "password", "passwd", "pwd",
    "pass", "secret", "client_secret", "auth", "authorization", "session",
    "session_id", "sessionid", "sid", "cookie", "sig", "signature",
    "expires", "expiry", "expiration", "expire", "credential",
    "credentials", "private_key", "access_key", "x-api-key",
})
_SENSITIVE_SUBSTRINGS = (
    "token", "password", "passwd", "secret", "apikey", "api_key",
    "credential", "session", "cookie", "signature", "privatekey",
    "accesskey",
)
_SENSITIVE_PREFIXES = ("x-amz-", "x-goog-")


def _is_sensitive_param(name: str) -> bool:
    key = str(name or "").strip().lower()
    if not key:
        return False
    if key in _SENSITIVE_EXACT or key.replace("-", "_") in _SENSITIVE_EXACT:
        return True
    if key.startswith(_SENSITIVE_PREFIXES):
        return True
    compact = key.replace("-", "").replace("_", "")
    if compact in _SENSITIVE_EXACT:
        return True
    if any(part in key for part in _SENSITIVE_SUBSTRINGS):
        return True
    if "expir" in key:
        return True
    # "auth" broadly, but an ordinary "author" parameter is not a credential.
    if "auth" in key and key != "author":
        return True
    return False


def _cap(text: str, limit: int) -> str:
    text = str(text or "")
    if len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def sanitize_url(url) -> str:
    """Return ``url`` without userinfo, fragment, or sensitive query params."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except ValueError:
        return _cap(scrub_text(raw), MAX_URL_LEN)
    netloc = parts.netloc
    # Strip userinfo (user:password@host) entirely; keep host and port.
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[-1]
    query = ""
    if parts.query:
        kept = [
            (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not _is_sensitive_param(k)
        ]
        query = urlencode(kept, doseq=True)
    try:
        cleaned = urlunsplit((parts.scheme, netloc, parts.path, query, ""))
    except ValueError:
        return _cap(raw.split("#", 1)[0], MAX_URL_LEN)
    return _cap(cleaned, MAX_URL_LEN)


_URL_RE = re.compile(r"https?://[^\s\"'<>)\]}]+", re.IGNORECASE)
# key=value / key: value secrets in free text (exception messages etc.).
_SECRET_KV_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|access_token|refresh_token|"
    r"api_key|apikey|authorization|auth|session|cookie|signature|sig|"
    r"client_secret|access_key)\b(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;\"'<>]+)"
)
_BEARER_RE = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+")


def scrub_text(text) -> str:
    """Scrub URLs and embedded ``key=value`` secrets from free text."""
    out = str(text or "")
    out = _URL_RE.sub(lambda m: sanitize_url(m.group(0)), out)
    out = _SECRET_KV_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}[redacted]", out)
    out = _BEARER_RE.sub(lambda m: f"{m.group(1)} [redacted]", out)
    return _cap(out, MAX_MESSAGE_LEN)


def _sanitize_entry(entry, when=None):
    if not isinstance(entry, dict):
        return None
    category = str(entry.get("category") or CATEGORY_IMPORT).strip().lower()
    if category not in CATEGORIES:
        category = CATEGORY_IMPORT
    level = str(entry.get("level") or LEVEL_INFO).strip().lower()
    if level not in LEVELS:
        level = LEVEL_INFO
    try:
        ts = float(entry.get("ts") if entry.get("ts") is not None else (when or time.time()))
    except (TypeError, ValueError):
        ts = float(when or time.time())
    try:
        count = max(1, int(entry.get("count") or 1))
    except (TypeError, ValueError):
        count = 1
    # Titles can carry pasted secrets too; scrub them like messages.
    title = _cap(scrub_text(entry.get("title") or ""), MAX_TITLE_LEN)
    message = scrub_text(entry.get("message") or "")
    clean = {
        "ts": ts,
        "category": category,
        "level": level,
        "title": title,
        "url": sanitize_url(entry.get("url") or ""),
        "message": message,
        "count": count,
    }
    # Structured message (issue #174): keep only a known template key and
    # scrubbed params; an unknown key is dropped so stored data can never
    # smuggle an arbitrary format string into the display formatter.
    msg_key = str(entry.get("msg_key") or "")
    if msg_key in MESSAGE_TEMPLATES:
        params = entry.get("msg_params")
        clean_params = {}
        if isinstance(params, dict):
            for name, value in params.items():
                name = str(name or "")[:40]
                if not name:
                    continue
                if isinstance(value, bool):
                    clean_params[name] = int(value)
                elif isinstance(value, int):
                    clean_params[name] = value
                else:
                    clean_params[name] = scrub_text(value)
        clean["msg_key"] = msg_key
        clean["msg_params"] = clean_params
    return clean


def _identity(entry):
    return (entry["category"], entry["url"], entry["message"])


def _coalesce_into(entries, new_entry):
    """Append ``new_entry`` to oldest-first ``entries``, coalescing repeats.

    Only identical error entries coalesce (same category, URL, and message):
    the existing entry's timestamp and title refresh, its repeat count
    grows, and it moves to the newest position so a dead feed on a schedule
    cannot flood the log with one row per attempt.
    """
    if new_entry["level"] == LEVEL_ERROR:
        ident = _identity(new_entry)
        for idx in range(len(entries) - 1, -1, -1):
            existing = entries[idx]
            if existing["level"] == LEVEL_ERROR and _identity(existing) == ident:
                existing["ts"] = new_entry["ts"]
                if new_entry["title"]:
                    existing["title"] = new_entry["title"]
                existing["count"] = int(existing.get("count") or 1) + int(new_entry.get("count") or 1)
                entries.append(entries.pop(idx))
                return
    entries.append(new_entry)


def _prune(entries, now, max_entries, max_age_days):
    cutoff = now - max_age_days * 86400.0
    kept = [e for e in entries if float(e.get("ts") or 0) >= cutoff]
    if len(kept) > max_entries:
        kept = kept[-max_entries:]
    return kept


def format_timestamp(ts) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


_CATEGORY_LABELS = {
    CATEGORY_IMPORT: "Import",
    CATEGORY_FETCH: "Feed error",
    CATEGORY_FULLTEXT: "Full text",
}
_LEVEL_LABELS = {LEVEL_INFO: "Info", LEVEL_ERROR: "Error"}


def render_message(entry, translate=None) -> str:
    """An entry's message in the language active *now* (issue #174).

    Entries with a ``msg_key`` are rebuilt from the template at display
    time, so they follow a later language change; anything else (older
    entries, free-text reasons) returns the stored message unchanged.
    ``translate`` defaults to the installed gettext catalog, resolved
    lazily so this module keeps loading without the i18n stack.
    """
    msg_key = str((entry or {}).get("msg_key") or "")
    if msg_key not in MESSAGE_TEMPLATES:
        return str((entry or {}).get("message") or "")
    if translate is None:
        try:
            from core.i18n import _ as translate
        except Exception:
            translate = lambda text: text  # noqa: E731
    try:
        return str(translate(msg_key)).format(**dict(entry.get("msg_params") or {}))
    except Exception:
        return str(entry.get("message") or "")


def format_entry(entry, category_labels=None, level_labels=None) -> str:
    """One entry as a linear, screen-reader-friendly text block."""
    cat_labels = category_labels or _CATEGORY_LABELS
    lvl_labels = level_labels or _LEVEL_LABELS
    lines = [
        f"Time: {format_timestamp(entry.get('ts'))}",
        f"Category: {cat_labels.get(entry.get('category'), entry.get('category') or '')}",
        f"Level: {lvl_labels.get(entry.get('level'), entry.get('level') or '')}",
    ]
    if entry.get("title"):
        lines.append(f"Feed: {entry['title']}")
    if entry.get("url"):
        lines.append(f"URL: {entry['url']}")
    lines.append(f"Message: {render_message(entry)}")
    count = int(entry.get("count") or 1)
    if count > 1:
        lines.append(f"Repeated: {count} times")
    return "\n".join(lines)


def format_entries(entries, category_labels=None, level_labels=None) -> str:
    """All entries (newest first) as plain text for copy/export."""
    blocks = [format_entry(e, category_labels, level_labels) for e in entries or []]
    return "\n\n".join(blocks)


def filter_entries(entries, category=None):
    if not category or category == "all":
        return list(entries or [])
    return [e for e in entries or [] if e.get("category") == category]


class RssLog:
    """Bounded persistent RSS log stored as JSON beside the app data."""

    def __init__(self, path=None, max_entries=MAX_ENTRIES, max_age_days=MAX_AGE_DAYS):
        self._path = path
        self._max_entries = int(max_entries)
        self._max_age_days = float(max_age_days)
        self._lock = threading.RLock()

    @property
    def path(self) -> str:
        if self._path:
            return self._path
        # Lazy import: keeps core.rss_log free of any core.config import
        # chain at module load (headless tests, no circular-import risk).
        from core.config import get_data_dir

        return os.path.join(get_data_dir(), LOG_FILENAME)

    # -- storage -------------------------------------------------------
    def _load_locked(self, now=None):
        now = float(now if now is not None else time.time())
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            return []
        raw = data.get("entries") if isinstance(data, dict) else data
        if not isinstance(raw, list):
            return []
        entries = []
        for item in raw:
            clean = _sanitize_entry(item, when=now)
            if clean is not None:
                entries.append(clean)
        return _prune(entries, now, self._max_entries, self._max_age_days)

    def _save_locked(self, entries):
        path = self.path
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        tmp_path = f"{path}.tmp-{threading.get_ident()}"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump({"entries": entries}, fh, ensure_ascii=False, indent=1)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp_path, path)

    # -- public API (never raises) -------------------------------------
    def entries(self, category=None, now=None):
        """Entries newest first, pruned to the configured bounds."""
        try:
            with self._lock:
                loaded = self._load_locked(now=now)
            return filter_entries(list(reversed(loaded)), category)
        except Exception:
            return []

    def record(self, category, level, title="", url="", message="", when=None,
               msg_key="", msg_params=None) -> bool:
        entry = {
            "category": category, "level": level, "title": title,
            "url": url, "message": message, "ts": when,
        }
        if msg_key:
            entry["msg_key"] = msg_key
            entry["msg_params"] = dict(msg_params or {})
        return self.record_batch([entry])

    def record_batch(self, batch, now=None) -> bool:
        """Append a batch in one write; never raises into app code."""
        try:
            now = float(now if now is not None else time.time())
            new_entries = []
            for item in batch or []:
                clean = _sanitize_entry(item, when=now)
                if clean is not None:
                    new_entries.append(clean)
            if not new_entries:
                return True
            with self._lock:
                entries = self._load_locked(now=now)
                for clean in new_entries:
                    _coalesce_into(entries, clean)
                entries = _prune(entries, now, self._max_entries, self._max_age_days)
                self._save_locked(entries)
            return True
        except Exception:
            return False

    def clear(self) -> bool:
        try:
            with self._lock:
                try:
                    os.remove(self.path)
                except FileNotFoundError:
                    pass
            return True
        except Exception:
            return False


_default_log = None
_default_log_lock = threading.Lock()


def get_default_log() -> RssLog:
    global _default_log
    if _default_log is None:
        with _default_log_lock:
            if _default_log is None:
                _default_log = RssLog()
    return _default_log


def set_default_log(log):
    """Test seam: replace the process-wide log (or None to reset)."""
    global _default_log
    with _default_log_lock:
        _default_log = log


def record_rss_log(category, level, title="", url="", message="", when=None,
                   msg_key="", msg_params=None) -> bool:
    try:
        return get_default_log().record(
            category, level, title, url, message, when=when,
            msg_key=msg_key, msg_params=msg_params,
        )
    except Exception:
        return False


def record_rss_log_batch(batch, now=None) -> bool:
    try:
        return get_default_log().record_batch(batch, now=now)
    except Exception:
        return False


def load_rss_log(category=None):
    try:
        return get_default_log().entries(category=category)
    except Exception:
        return []


def clear_rss_log() -> bool:
    try:
        return get_default_log().clear()
    except Exception:
        return False

# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""YouTube audio streams without yt-dlp.

A Python port of the player-resolve half of lib_YTPYP (``ytpipe_core``), the
core of foo_ytpyp (https://github.com/amanKG777/foo_ytpyp, MIT, (c) 2026 Aman
Kumar Gupta). YouTube's own app clients (Vision Pro, iPhone, Android VR) get
plain googlevideo URLs from InnerTube's ``player`` endpoint: no signature
cipher, no JavaScript runtime, one request of about 0.1 s. yt-dlp needs a
process launch, a player-JS download and Deno for the same answer (4-7 s).

Only YouTube playback uses this. yt-dlp still handles every other site, video
downloads, transcripts/comments and channel listings (this API's listings
carry no upload dates), and stays the fallback when every client here fails.
"""

from __future__ import annotations

import logging
import os
import secrets
import threading
import time
from urllib.parse import parse_qs, urlsplit

import requests

from core import utils
from core.youtube_fulltext import video_id_from_url

log = logging.getLogger(__name__)

_VISIONOS_UA = "com.google.visionos.youtube/1.02(RealityDevice14,1; U; CPU visionOS 25_6_0 like Mac OS X; GB)"
_VISIONOS = {
    "clientName": "VISIONOS",
    "clientVersion": "1.02",
    "clientScreen": "WATCH",
    "platform": "MOBILE",
    "deviceMake": "Apple",
    "deviceModel": "RealityDevice14,1",
    "osName": "visionOS",
    "osVersion": "25.6.0.23O471",
    "hl": "en-GB",
    "gl": "GB",
    "utcOffsetMinutes": 0,
}
_IOS_UA = "com.google.ios.youtube/21.03.2 (iPhone16,2; U; CPU iOS 18_7_2 like Mac OS X; en_US)"
_IOS = {
    "clientName": "IOS",
    "clientVersion": "21.03.2",
    "deviceMake": "Apple",
    "deviceModel": "iPhone16,2",
    "osName": "iOS",
    "osVersion": "18.7.2.22H124",
    "hl": "en",
    "gl": "US",
}
_ANDROID_VR = {"clientName": "ANDROID_VR", "clientVersion": "1.56.21", "hl": "en", "gl": "US"}
_GOOGLEAPIS_PLAYER = "https://youtubei.googleapis.com/youtubei/v1/player?prettyPrint=false"
_ANDROID_VR_PLAYER = "https://www.youtube.com/youtubei/v1/player?key=AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8"
_NONCE_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"

# A cached URL is reused while under 3 h old and over 10 min from its expire=.
_MAX_CACHE_AGE_S = 3 * 3600
_EXPIRY_MARGIN_S = 600
_MAX_CACHE = 256
_cache: dict[str, tuple[float, int, dict]] = {}
_visitor: list = []  # [visitor_data, fetched_monotonic]
_lock = threading.Lock()


def _nonce(n: int) -> str:
    return "".join(secrets.choice(_NONCE_ALPHABET) for _ in range(n))


def _post(url: str, payload: dict, ua: str, timeout: float) -> dict:
    response = requests.post(
        url,
        json=payload,
        headers={"User-Agent": ua, "X-Goog-Api-Format-Version": "2"},
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, dict) else {}


def _visitor_data(timeout: float) -> str:
    with _lock:
        if _visitor and time.monotonic() - _visitor[1] < 24 * 3600:
            return _visitor[0]
    try:
        data = _post(
            "https://www.youtube.com/youtubei/v1/visitor_id?prettyPrint=false",
            {"context": {"client": _VISIONOS}},
            _VISIONOS_UA,
            timeout,
        )
        value = str((data.get("responseContext") or {}).get("visitorData") or "")
    except Exception as exc:
        log.debug("InnerTube visitor_id failed: %s", exc)
        return ""
    if value:
        with _lock:
            _visitor[:] = [value, time.monotonic()]
    return value


def _request(client: str, video_id: str, timeout: float) -> tuple[dict, str]:
    body = {"videoId": video_id, "contentCheckOk": True, "racyCheckOk": True}
    if client == "VISIONOS":
        cpn = _nonce(16)
        ctx = dict(_VISIONOS)
        visitor = _visitor_data(timeout)
        if visitor:
            ctx["visitorData"] = visitor
        body.update(
            context={"client": ctx, "request": {"internalExperimentFlags": [], "useSsl": True}, "user": {"lockedSafetyMode": False}},
            cpn=cpn,
        )
        url = f"{_GOOGLEAPIS_PLAYER}&t={_nonce(12)}&id={video_id}"
        return _post(url, body, _VISIONOS_UA, timeout), cpn
    if client == "IOS":
        cpn = _nonce(16)
        body.update(context={"client": _IOS}, cpn=cpn)
        return _post(_GOOGLEAPIS_PLAYER, body, _IOS_UA, timeout), cpn
    body["context"] = {"client": _ANDROID_VR}
    return _post(_ANDROID_VR_PLAYER, body, "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", timeout), ""


def _format_rank(fmt: dict) -> tuple:
    """Original-language track over AI dubs, normal over DRC audio, then bitrate."""
    track = fmt.get("audioTrack")
    if isinstance(track, dict):
        original = bool(track.get("audioIsDefault")) or "original" in str(track.get("displayName") or "").lower()
    else:
        original = True
    return (original, not bool(fmt.get("isDrc")), int(fmt.get("bitrate") or 0))


def parse_player_response(video_id: str, cpn: str, data: dict) -> dict:
    """Turn one InnerTube player response into a yt-dlp-shaped info dict."""
    status = data.get("playabilityStatus") or {}
    if status.get("status") != "OK":
        raise RuntimeError(f"{status.get('status') or 'UNKNOWN'}: {status.get('reason') or 'video unplayable'}")
    details = data.get("videoDetails") or {}
    if details.get("videoId") and details["videoId"] != video_id:
        raise RuntimeError(f"player returned a different video ({details['videoId']})")
    formats = [
        f
        for f in (data.get("streamingData") or {}).get("adaptiveFormats") or []
        if isinstance(f, dict) and str(f.get("mimeType") or "").startswith("audio/") and f.get("url")
    ]
    if not formats:
        raise RuntimeError("no direct audio streams in response")
    best = max(formats, key=_format_rank)
    url = str(best["url"])
    # Without the playback nonce googlevideo throttles or cuts the stream off.
    if cpn and "cpn" not in parse_qs(urlsplit(url).query):
        url += ("&" if "?" in url else "?") + f"cpn={cpn}"
    mime = str(best.get("mimeType") or "audio/webm")
    try:
        duration = int(details.get("lengthSeconds") or 0)
    except (TypeError, ValueError):
        duration = 0
    return {
        "id": video_id,
        "url": url,
        "title": str(details.get("title") or ""),
        "uploader": str(details.get("author") or ""),
        "duration": duration or None,
        "ext": "webm" if "webm" in mime else "m4a",
        "format_id": str(best.get("itag") or ""),
        "http_headers": {"User-Agent": utils.HEADERS.get("User-Agent", "Mozilla/5.0")},
        "innertube": True,
    }


def _expiry(url: str) -> int:
    try:
        return int((parse_qs(urlsplit(url).query).get("expire") or ["0"])[0])
    except (TypeError, ValueError):
        return 0


def resolve_audio(url: str, *, timeout_s: float = 10.0) -> dict | None:
    """Best audio stream for a YouTube video URL, or None on any failure."""
    video_id = video_id_from_url(url)
    if not video_id:
        return None
    now = time.time()
    with _lock:
        hit = _cache.get(video_id)
        if hit and now - hit[0] < _MAX_CACHE_AGE_S and (not hit[1] or now + _EXPIRY_MARGIN_S < hit[1]):
            return dict(hit[2])
    timeout = max(3.0, min(float(timeout_s or 10.0), 20.0))
    errors = []
    for client in ("VISIONOS", "IOS", "ANDROID_VR"):
        try:
            data, cpn = _request(client, video_id, timeout)
            info = parse_player_response(video_id, cpn, data)
        except Exception as exc:
            errors.append(f"{client}: {exc}")
            continue
        with _lock:
            if len(_cache) >= _MAX_CACHE:
                _cache.pop(min(_cache, key=lambda k: _cache[k][0]), None)
            _cache[video_id] = (now, _expiry(info["url"]), info)
        return dict(info)
    log.info("InnerTube could not resolve %s (%s)", video_id, "; ".join(errors))
    return None


def invalidate(url: str) -> None:
    with _lock:
        _cache.pop(video_id_from_url(url), None)


def download_audio(url: str, dest_dir: str, *, should_continue=None, chunk_bytes: int = 8 * 1024 * 1024) -> str | None:
    """Download a video's audio to ``dest_dir/<id>.<ext>`` with plain range GETs.

    googlevideo throttles one long GET; 8 MB ranged requests (what YouTube's
    own clients do) run at line speed. Returns the file path or None.
    """
    info = resolve_audio(url)
    if not info:
        return None
    final_path = os.path.join(dest_dir, f"{info['id']}.{info['ext']}")
    if os.path.isfile(final_path) and os.path.getsize(final_path) > 0:
        return final_path
    part = final_path + ".part"
    step = max(1024, int(chunk_bytes))
    headers = dict(info["http_headers"])
    try:
        os.makedirs(dest_dir, exist_ok=True)
        with requests.Session() as session, open(part, "wb") as out:
            start, total = 0, None
            while total is None or start < total:
                if should_continue is not None and not should_continue():
                    raise RuntimeError("cancelled")
                headers["Range"] = f"bytes={start}-{start + step - 1}"
                response = session.get(info["url"], headers=headers, timeout=30)
                if response.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {response.status_code}")
                if not response.content:
                    raise RuntimeError("empty range response")
                if response.status_code == 200:
                    total = len(response.content)
                else:
                    size = str(response.headers.get("Content-Range", "")).rsplit("/", 1)[-1]
                    total = int(size) if size.isdigit() else None
                out.write(response.content)
                start += len(response.content)
                if total is None and len(response.content) < step:
                    break  # size unknown: a short range is the last one
        os.replace(part, final_path)
        return final_path
    except Exception as exc:
        log.info("InnerTube audio download failed for %s: %s", info["id"], exc)
        invalidate(url)
        try:
            os.remove(part)
        except OSError:
            pass
        return None

import pytest

from core import youtube_innertube as yi


def _response(formats, video_id="dQw4w9WgXcQ"):
    return {
        "playabilityStatus": {"status": "OK"},
        "videoDetails": {"videoId": video_id, "title": "T", "author": "A", "lengthSeconds": "213"},
        "streamingData": {"adaptiveFormats": formats},
    }


def test_picks_original_track_non_drc_then_bitrate_and_adds_cpn():
    formats = [
        {"mimeType": 'video/mp4; codecs="avc1"', "url": "https://v/video?x=1", "bitrate": 9_000_000},
        {"mimeType": 'audio/webm; codecs="opus"', "url": "https://v/dub?x=1", "bitrate": 200_000,
         "audioTrack": {"audioIsDefault": False, "displayName": "French"}},
        {"mimeType": 'audio/webm; codecs="opus"', "url": "https://v/drc?x=1", "bitrate": 300_000, "isDrc": True},
        {"mimeType": 'audio/webm; codecs="opus"', "url": "https://v/best?x=1", "bitrate": 160_000, "itag": 251},
        {"mimeType": 'audio/mp4; codecs="mp4a"', "signatureCipher": "s=abc", "bitrate": 999_999},
    ]
    info = yi.parse_player_response("dQw4w9WgXcQ", "NONCE", _response(formats))
    assert info["url"] == "https://v/best?x=1&cpn=NONCE"
    assert (info["title"], info["duration"], info["ext"], info["format_id"]) == ("T", 213, "webm", "251")


@pytest.mark.parametrize(
    "data",
    [
        {"playabilityStatus": {"status": "LOGIN_REQUIRED", "reason": "Sign in"}},
        _response([], video_id="dQw4w9WgXcQ"),
        _response([{"mimeType": "audio/webm", "url": "https://v/a"}], video_id="otherVideo1"),
    ],
)
def test_rejects_unplayable_empty_and_mismatched_responses(data):
    with pytest.raises(RuntimeError):
        yi.parse_player_response("dQw4w9WgXcQ", "", data)


def test_resolve_falls_through_clients_and_caches(monkeypatch):
    calls = []

    def fake_request(client, video_id, timeout):
        calls.append(client)
        if client != "ANDROID_VR":
            raise RuntimeError("blocked")
        return _response([{"mimeType": "audio/mp4", "url": "https://v/a?expire=9999999999"}]), ""

    yi._cache.clear()
    monkeypatch.setattr(yi, "_request", fake_request)
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ&start_radio=1"
    assert yi.resolve_audio(url)["url"] == "https://v/a?expire=9999999999"
    assert yi.resolve_audio(url)["ext"] == "m4a"
    assert calls == ["VISIONOS", "IOS", "ANDROID_VR"]  # second call served from cache
    assert yi.resolve_audio("https://example.com/watch?v=dQw4w9WgXcQ") is None


def test_download_audio_uses_ranges(monkeypatch, tmp_path):
    blob = bytes(range(256)) * 50  # 12800 bytes

    class Resp:
        def __init__(self, start, end):
            self.content = blob[start : end + 1]
            self.status_code = 206
            self.headers = {"Content-Range": f"bytes {start}-{start + len(self.content) - 1}/{len(blob)}"}

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, headers, timeout):
            start, end = headers["Range"][6:].split("-")
            return Resp(int(start), int(end))

    monkeypatch.setattr(yi, "resolve_audio", lambda url: {"id": "vid", "ext": "webm", "url": "u", "http_headers": {}})
    monkeypatch.setattr(yi.requests, "Session", Session)
    monkeypatch.setattr(yi, "invalidate", lambda url: None)
    path = yi.download_audio("x", str(tmp_path), chunk_bytes=5000)  # three ranges
    assert open(path, "rb").read() == blob

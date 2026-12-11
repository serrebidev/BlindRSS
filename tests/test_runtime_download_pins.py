# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""The Windows direct-download fallbacks are pinned and fail closed.

WinGet stays first; when it is unavailable the FFmpeg fallback fetches one
exact BtbN month-end build (never the old floating gyan.dev zip) and the
VLC fallback its exact installer, each verified against the publisher's
SHA-256 before anything is extracted or run.
"""

import hashlib
import os
import sys
import zipfile
from unittest.mock import MagicMock

sys.modules.setdefault("winreg", MagicMock())
import core.dependency_check as dep


def _make_ffmpeg_zip(path, members=None):
    top = "ffmpeg-n9.1-7-gb19b76de55-win64-gpl-shared-9.1"
    if members is None:
        members = {
            f"{top}/LICENSE.txt": b"GPL",
            f"{top}/bin/ffmpeg.exe": b"ffmpeg",
            f"{top}/bin/ffprobe.exe": b"ffprobe",
            f"{top}/bin/ffplay.exe": b"ffplay",
            f"{top}/bin/avcodec-63.dll": b"dll",
            f"{top}/doc/ffmpeg.html": b"docs",
            f"{top}/include/libavcodec/avcodec.h": b"header",
        }
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _windows_fallback(monkeypatch, tmp_path, payload_writer, sha256=None):
    """Run _install_ffmpeg_fallback on a fake Windows box.

    ``payload_writer(zip_path)`` plays the download; when ``sha256`` is
    given the pin is pointed at it, so a synthetic zip can pass.
    """
    monkeypatch.setattr(dep.platform, "system", lambda: "Windows")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    logs = []
    monkeypatch.setattr(dep, "_log", logs.append)
    added = []
    monkeypatch.setattr(dep, "_add_bin_to_user_path", added.append)

    def fake_download(url, dest):
        assert url == dep._FFMPEG_FALLBACK_URL
        payload_writer(dest)
        return True

    monkeypatch.setattr(dep, "_download_file", fake_download)
    if sha256 is not None:
        monkeypatch.setattr(dep, "_FFMPEG_FALLBACK_SHA256", sha256)
    return logs, added


def test_ffmpeg_pin_is_a_month_end_btbn_build_with_a_hash():
    assert "gyan.dev" not in dep._FFMPEG_FALLBACK_URL
    assert "latest" not in dep._FFMPEG_FALLBACK_URL
    assert "autobuild-2026-11-30-12-45" in dep._FFMPEG_FALLBACK_URL
    assert dep._FFMPEG_FALLBACK_URL.endswith(
        "ffmpeg-n9.1-7-gb19b76de55-win64-gpl-shared-9.1.zip"
    )
    assert len(dep._FFMPEG_FALLBACK_SHA256) == 64
    int(dep._FFMPEG_FALLBACK_SHA256, 16)
    assert len(dep._VLC_FALLBACK_SHA256) == 64
    int(dep._VLC_FALLBACK_SHA256, 16)


def test_checksum_mismatch_deletes_download_and_keeps_existing_install(
    monkeypatch, tmp_path
):
    extract = tmp_path / "BlindRSS" / "ffmpeg" / "extract" / "old" / "bin"
    extract.mkdir(parents=True)
    (extract / "ffmpeg.exe").write_bytes(b"working old copy")
    logs, added = _windows_fallback(
        monkeypatch, tmp_path, lambda dest: open(dest, "wb").write(b"tampered")
    )

    assert dep._install_ffmpeg_fallback() is False

    assert not (tmp_path / "BlindRSS" / "ffmpeg" / "ffmpeg.zip").exists()
    assert (extract / "ffmpeg.exe").read_bytes() == b"working old copy"
    assert added == []
    assert any("did not match the checksum" in line for line in logs)


def test_verified_zip_installs_bin_and_licence_only(monkeypatch, tmp_path):
    probe = tmp_path / "probe.zip"
    sha = _make_ffmpeg_zip(probe)
    payload = probe.read_bytes()
    _logs, added = _windows_fallback(
        monkeypatch,
        tmp_path,
        lambda dest: open(dest, "wb").write(payload),
        sha256=sha,
    )

    assert dep._install_ffmpeg_fallback() is True

    assert len(added) == 1
    bin_dir = added[0]
    for name in ("ffmpeg.exe", "ffprobe.exe", "ffplay.exe", "avcodec-63.dll"):
        assert os.path.isfile(os.path.join(bin_dir, name)), name
    assert os.path.isfile(os.path.join(os.path.dirname(bin_dir), "LICENSE.txt"))
    assert not os.path.exists(os.path.join(os.path.dirname(bin_dir), "doc"))
    assert not os.path.exists(os.path.join(os.path.dirname(bin_dir), "include"))
    assert bin_dir in os.environ["PATH"].split(os.pathsep)
    assert not (tmp_path / "BlindRSS" / "ffmpeg" / "ffmpeg.zip").exists()


def test_unsafe_archive_entry_refuses_the_whole_zip(monkeypatch, tmp_path):
    probe = tmp_path / "probe.zip"
    top = "ffmpeg-x"
    sha = _make_ffmpeg_zip(
        probe,
        {
            f"{top}/bin/ffmpeg.exe": b"ffmpeg",
            f"{top}/bin/ffprobe.exe": b"ffprobe",
            "../evil.exe": b"evil",
        },
    )
    payload = probe.read_bytes()
    _logs, added = _windows_fallback(
        monkeypatch,
        tmp_path,
        lambda dest: open(dest, "wb").write(payload),
        sha256=sha,
    )

    assert dep._install_ffmpeg_fallback() is False
    assert added == []
    assert not (tmp_path / "evil.exe").exists()
    assert not (tmp_path / "BlindRSS" / "ffmpeg" / "extract").exists()


def test_zip_without_ffprobe_is_refused(monkeypatch, tmp_path):
    probe = tmp_path / "probe.zip"
    sha = _make_ffmpeg_zip(probe, {"ffmpeg-x/bin/ffmpeg.exe": b"ffmpeg"})
    payload = probe.read_bytes()
    _logs, added = _windows_fallback(
        monkeypatch,
        tmp_path,
        lambda dest: open(dest, "wb").write(payload),
        sha256=sha,
    )

    assert dep._install_ffmpeg_fallback() is False
    assert added == []


def test_vlc_checksum_mismatch_never_runs_the_installer(monkeypatch, tmp_path):
    monkeypatch.setattr(dep.platform, "system", lambda: "Windows")
    monkeypatch.setattr(dep, "_log", lambda _msg: None)
    monkeypatch.setattr(dep.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(
        dep,
        "_download_file",
        lambda _url, dest: bool(open(dest, "wb").write(b"tampered")),
    )
    ran = []
    monkeypatch.setattr(dep, "_run_quiet", lambda cmd, **kw: ran.append(cmd) or 0)

    assert dep._install_vlc_fallback() is False
    assert ran == []
    assert list(tmp_path.iterdir()) == []

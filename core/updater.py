# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import glob
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
import hashlib
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

from packaging.version import Version, InvalidVersion

from core.i18n import _

from core.config import APP_DIR, is_windows_installed_build
from core.utils import safe_requests_get
from core.version import APP_VERSION
from core.update_config import (
    EXE_NAME,
    FORGEJO_API_BASE,
    FORGEJO_API_ROOT,
    POSIX_UPDATE_HELPER_NAME,
    WINDOWS_UPDATE_HELPER_NAME,
    current_platform,
    platform_asset_extension,
    platform_manifest_name,
)

log = logging.getLogger(__name__)

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)(?:\.(\d+))?$")

# A restarted app can begin while the detached update helper is still writing
# its log, showing a failure dialog, or cleaning its working directory.  Never
# let startup cleanup race a fresh helper.  Successful helpers remove their own
# artifacts; these windows apply only to abandoned/failed leftovers.
_UPDATE_TEMP_STALE_SECONDS = 24 * 60 * 60
_UPDATE_BACKUP_STALE_SECONDS = 30 * 24 * 60 * 60


def _normalize_thumbprint(value: Optional[str]) -> str:
    if not value:
        return ""
    return value.replace(" ", "").strip().upper()


def _normalize_thumbprints(values: Iterable[str]) -> Tuple[str, ...]:
    normalized = {_normalize_thumbprint(value) for value in values if value}
    normalized.discard("")
    return tuple(sorted(normalized))


def _env_thumbprints() -> Tuple[str, ...]:
    raw = os.environ.get("BLINDRSS_TRUSTED_SIGNING_THUMBPRINTS", "")
    if not raw:
        return ()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _extract_manifest_thumbprints(payload: dict) -> Tuple[str, ...]:
    raw = payload.get("signing_thumbprints") or payload.get("signing_thumbprint")
    if isinstance(raw, str):
        return (raw,)
    if isinstance(raw, list):
        return tuple(str(item).strip() for item in raw if item)
    return ()


@dataclass
class UpdateInfo:
    version: Version
    tag: str
    published_at: str
    notes_summary: str
    asset_name: str
    download_url: str
    sha256: str
    signing_thumbprints: Tuple[str, ...] = ()
    asset_kind: str = "archive"
    # Alternate URLs for the same bytes (the Forgejo API asset endpoint), tried
    # when the primary download URL fails with a transient error.
    download_fallback_urls: Tuple[str, ...] = ()


@dataclass
class UpdateCheckResult:
    status: str
    message: str
    info: Optional[UpdateInfo] = None


def _parse_version(value: str) -> Optional[Version]:
    if not value:
        return None
    value = str(value).strip()
    m = _SEMVER_RE.match(value)
    if not m:
        return None
    major, minor, patch = m.groups()
    normalized = f"{int(major)}.{int(minor)}.{int(patch or 0)}"
    try:
        return Version(normalized)
    except InvalidVersion:
        return None


def _format_version_tag(version: Version) -> str:
    return f"v{version.major}.{version.minor}.{version.micro}"


def _dedupe_paths(paths: Iterable[str]) -> Tuple[str, ...]:
    seen = set()
    out = []
    for path in paths:
        raw = str(path or "").strip()
        if not raw:
            continue
        key = os.path.normcase(os.path.abspath(raw))
        if key in seen:
            continue
        seen.add(key)
        out.append(raw)
    return tuple(out)


def _powershell_executables() -> Tuple[str, ...]:
    candidates = []
    for name in ("pwsh", "powershell"):
        path = shutil.which(name)
        if path:
            candidates.append(path)

    system_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    candidates.extend(
        [
            os.path.join(system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
            os.path.join(system_root, "Sysnative", "WindowsPowerShell", "v1.0", "powershell.exe"),
        ]
    )
    return _dedupe_paths(path for path in candidates if os.path.isfile(path) or shutil.which(path))


def _ps_single_quote(value: str) -> str:
    return "'" + str(value or "").replace("'", "''") + "'"


# Forgejo's download and API front ends both return these often enough that a
# attempt turns a routine update check into a hard failure for the user (reported
# as "503 Service Unavailable" on BlindRSS-update.json).  Retrying, and trying
# the API asset endpoint as a second path to the same bytes, makes the check
# survive a blip instead of telling every user the release is broken.
_TRANSIENT_STATUS_CODES = frozenset({408, 425, 429, 500, 502, 503, 504})
_HTTP_ATTEMPTS = 3
_HTTP_RETRY_BACKOFF_SECONDS = (1.0, 3.0)
_RETRY_AFTER_CAP_SECONDS = 10.0


class _UpdateCanceled(Exception):
    """Raised inside the download loop when the user cancels; never retried."""


def _retry_delay(attempt_index: int, resp=None) -> float:
    """Seconds to wait before the retry that follows ``attempt_index``."""
    delay = _HTTP_RETRY_BACKOFF_SECONDS[
        min(attempt_index, len(_HTTP_RETRY_BACKOFF_SECONDS) - 1)
    ]
    if resp is not None:
        try:
            retry_after = float(str(resp.headers.get("Retry-After") or "").strip())
        except Exception:
            retry_after = 0.0
        if retry_after > 0:
            delay = min(max(delay, retry_after), _RETRY_AFTER_CAP_SECONDS)
    return delay


def _asset_url_candidates(asset: Optional[dict], *fallback_urls: str) -> Tuple[Tuple[str, dict], ...]:
    """Ordered ``(url, headers)`` pairs for fetching one release asset.

    ``browser_download_url`` points at Forgejo's download route; the API asset
    URL serves identical bytes through a different front end, so when one is
    having a bad minute the other usually still answers.
    """
    urls = []
    if isinstance(asset, dict):
        urls.append(str(asset.get("browser_download_url") or "").strip())
        urls.append(str(asset.get("url") or "").strip())
    urls.extend(str(url or "").strip() for url in fallback_urls)

    candidates = []
    seen = set()
    for url in urls:
        if not url or url in seen:
            continue
        seen.add(url)
        candidates.append((url, _asset_url_headers(url)))
    return tuple(candidates)


def _fallback_urls(asset: Optional[dict], primary_url: str) -> Tuple[str, ...]:
    """Alternate URLs for ``asset``, excluding the one already chosen."""
    primary = str(primary_url or "").strip()
    return tuple(
        candidate[0]
        for candidate in _asset_url_candidates(asset)
        if candidate[0] and candidate[0] != primary
    )


def _asset_url_headers(url: str) -> dict:
    # The API asset endpoint returns the asset's JSON metadata unless the request
    # explicitly asks for the bytes.
    if url.startswith(FORGEJO_API_BASE + "/"):
        return {"Accept": "application/octet-stream"}
    return {}


def _get_with_retry(
    candidates: Iterable[Tuple[str, dict]],
    *,
    timeout: int = 20,
    stream: bool = False,
    attempts: int = _HTTP_ATTEMPTS,
    on_retry=None,
):
    """GET the first candidate URL that answers, retrying transient failures.

    Returns ``(response, error_text)``.  Non-transient HTTP errors (404, 403 …)
    are returned as-is on the first candidate that produces one, because retrying
    them only delays the real message.
    """
    candidates = tuple(candidates)
    if not candidates:
        return None, _("No download URL available.")

    last_error = ""
    for attempt in range(max(1, attempts)):
        transient = False
        retry_resp = None
        for url, headers in candidates:
            try:
                resp = safe_requests_get(
                    url,
                    headers=dict(headers),
                    timeout=timeout,
                    stream=stream,
                    site_cookies=False,
                )
            except Exception as e:
                last_error = str(e)
                transient = True
                continue
            if resp.status_code in _TRANSIENT_STATUS_CODES:
                last_error = _("HTTP {status} from {url}").format(
                    status=resp.status_code, url=url
                )
                transient = True
                retry_resp = resp
                continue
            return resp, None
        if not transient or attempt >= attempts - 1:
            break
        delay = _retry_delay(attempt, retry_resp)
        if on_retry is not None:
            try:
                on_retry(attempt + 1, delay, last_error)
            except _UpdateCanceled:
                raise
            except Exception:
                pass
        log.info("Update fetch failed (%s); retrying in %.1fs", last_error, delay)
        time.sleep(delay)

    return None, last_error or _("Unknown network error.")


def _fetch_latest_release() -> Tuple[Optional[dict], Optional[str]]:
    url = f"{FORGEJO_API_ROOT}/releases/latest"
    headers = {"Accept": "application/json"}
    # No imported browser cookies: this is our own release API call, and the
    # user's Forgejo session cookies have no business travelling with it.
    resp, err = _get_with_retry(((url, headers),), timeout=15)
    if resp is None:
        return None, _("Network error while checking Forgejo: {error}").format(error=err)

    if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
        reset = resp.headers.get("X-RateLimit-Reset", "")
        msg = _("Forgejo API rate limit reached. Try again later.")
        if reset:
            msg = _("{msg} Reset time (epoch): {reset}").format(msg=msg, reset=reset)
        return None, msg

    if not resp.ok:
        return None, _("Forgejo API error: HTTP {status}").format(status=resp.status_code)

    try:
        return resp.json(), None
    except Exception as e:
        return None, _("Invalid Forgejo response: {error}").format(error=e)


def _find_release_asset(release: dict, name: str) -> Optional[dict]:
    assets = release.get("assets") or []
    for asset in assets:
        if asset.get("name") == name:
            return asset
    return None


def _download_json(
    url: str, timeout: int = 20, fallback_urls: Iterable[str] = ()
) -> Tuple[Optional[dict], Optional[str]]:
    candidates = _asset_url_candidates(None, url, *fallback_urls)
    try:
        resp, err = _get_with_retry(candidates, timeout=timeout)
        if resp is None:
            raise RuntimeError(err or "")
        resp.raise_for_status()
        return resp.json(), None
    except Exception as e:
        detail = str(e).strip()
        if detail:
            return None, _(
                "Failed to download update metadata: {error}. Forgejo may be "
                "temporarily unavailable; please try again in a few minutes."
            ).format(error=detail)
        return None, _(
            "Failed to download update metadata. Forgejo may be temporarily "
            "unavailable; please try again in a few minutes."
        )


def check_for_updates() -> UpdateCheckResult:
    current = _parse_version(APP_VERSION)
    if not current:
        return UpdateCheckResult("error", _("Invalid current version: {version}").format(version=APP_VERSION))

    release, err = _fetch_latest_release()
    if err:
        return UpdateCheckResult("error", err)
    if not release:
        return UpdateCheckResult("error", _("No release data from Forgejo."))

    tag = str(release.get("tag_name") or "").strip()
    latest = _parse_version(tag)
    if not latest:
        return UpdateCheckResult("error", _("Latest release tag is not semver: {tag}").format(tag=tag))

    if latest <= current:
        return UpdateCheckResult("up_to_date", _("BlindRSS is up to date ({version}).").format(version=_format_version_tag(current)))

    platform = current_platform()
    if not platform:
        return UpdateCheckResult("error", _("Auto-update is not supported on this platform ({platform}).").format(platform=sys.platform))

    manifest_name = platform_manifest_name(platform)
    asset_extension = platform_asset_extension(platform)

    manifest_asset = _find_release_asset(release, manifest_name)
    if not manifest_asset:
        return UpdateCheckResult("error", _("Update manifest '{manifest}' not found in release assets.").format(manifest=manifest_name))

    manifest, err = _download_json(
        manifest_asset.get("browser_download_url", ""),
        fallback_urls=(manifest_asset.get("url", ""),),
    )
    if err:
        return UpdateCheckResult("error", err)
    if not manifest:
        return UpdateCheckResult("error", _("Update manifest is empty."))

    manifest_version = _parse_version(str(manifest.get("version") or ""))
    if not manifest_version:
        return UpdateCheckResult("error", _("Update manifest has invalid version."))
    if manifest_version != latest:
        return UpdateCheckResult("error", _("Update manifest version does not match the latest release."))

    asset_name = manifest.get("asset") or manifest.get("asset_name") or ""
    if not asset_name:
        return UpdateCheckResult("error", _("Update manifest is missing asset name."))
    if not asset_name.endswith(asset_extension):
        return UpdateCheckResult("error", _("Update asset must be a {extension} file.").format(extension=asset_extension))

    asset = _find_release_asset(release, asset_name)
    if not asset:
        return UpdateCheckResult("error", _("Update asset '{name}' not found in release assets.").format(name=asset_name))

    download_url = asset.get("browser_download_url") or manifest.get("download_url") or ""
    if not download_url:
        return UpdateCheckResult("error", _("Update manifest is missing a download URL."))
    download_fallback_urls = _fallback_urls(asset, download_url)

    sha256 = str(manifest.get("sha256") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        return UpdateCheckResult("error", _("Update manifest has an invalid SHA-256 hash."))

    notes_summary = str(manifest.get("notes_summary") or "").strip()
    published_at = str(release.get("published_at") or manifest.get("published_at") or "")
    manifest_thumbprints = _extract_manifest_thumbprints(manifest)
    allowed_thumbprints = _normalize_thumbprints(list(manifest_thumbprints) + list(_env_thumbprints()))
    asset_kind = "archive"

    # Keep the ZIP fields canonical for existing/portable Windows clients, but
    # let installer-managed copies update through the installer so Add/Remove
    # Programs metadata and installed-file ownership stay current.
    if platform == "windows" and is_windows_installed_build():
        installer = manifest.get("installer")
        if isinstance(installer, dict):
            installer_name = str(
                installer.get("asset") or installer.get("asset_name") or ""
            ).strip()
            if not installer_name.lower().endswith(".exe"):
                return UpdateCheckResult("error", _("Windows installer asset must be an .exe file."))
            installer_asset = _find_release_asset(release, installer_name)
            if not installer_asset:
                return UpdateCheckResult(
                    "error",
                    _("Update installer '{name}' not found in release assets.").format(name=installer_name),
                )
            installer_sha256 = str(installer.get("sha256") or "").strip().lower()
            if not re.fullmatch(r"[0-9a-f]{64}", installer_sha256):
                return UpdateCheckResult("error", _("Update installer has an invalid SHA-256 hash."))
            installer_url = (
                installer_asset.get("browser_download_url")
                or installer.get("download_url")
                or ""
            )
            if not installer_url:
                return UpdateCheckResult("error", _("Update installer is missing a download URL."))
            asset_name = installer_name
            download_url = installer_url
            sha256 = installer_sha256
            asset_kind = "installer"
            download_fallback_urls = _fallback_urls(installer_asset, download_url)

    info = UpdateInfo(
        version=latest,
        tag=_format_version_tag(latest),
        published_at=published_at,
        notes_summary=notes_summary,
        asset_name=asset_name,
        download_url=download_url,
        sha256=sha256,
        signing_thumbprints=allowed_thumbprints,
        asset_kind=asset_kind,
        download_fallback_urls=download_fallback_urls,
    )
    return UpdateCheckResult("update_available", _("Update available."), info)


def _macos_app_bundle_root() -> Optional[str]:
    """Return the path to the running ``BlindRSS.app`` bundle, or None.

    For a frozen macOS build ``sys.executable`` is
    ``<root>/BlindRSS.app/Contents/MacOS/BlindRSS``; the bundle is three levels up.
    """
    try:
        exe = os.path.abspath(sys.executable)
    except Exception:
        return None
    bundle = os.path.dirname(os.path.dirname(os.path.dirname(exe)))
    if bundle.endswith(".app") and os.path.isdir(bundle):
        return bundle
    return None


def _posix_helper_search_roots() -> Tuple[str, ...]:
    """Directories that may hold ``update_helper.sh`` in a frozen build.

    PyInstaller 6 no longer puts bundled data files next to the executable:
    on macOS the executable lives in ``Contents/MacOS`` while data lands in
    ``Contents/Resources`` (mirrored into ``Contents/Frameworks``, which is
    what ``sys._MEIPASS`` points at); on Linux data lands in ``_internal/``
    beside the executable. Checking only ``APP_DIR`` therefore reported
    auto-update as unsupported on macOS/Linux even though the helper ships in
    every build. ``APP_DIR`` stays first so a helper placed next to the
    executable still wins.
    """
    roots = [APP_DIR]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(str(meipass))
    bundle = _macos_app_bundle_root()
    if bundle:
        roots.append(os.path.join(bundle, "Contents", "Frameworks"))
        roots.append(os.path.join(bundle, "Contents", "Resources"))
    roots.append(os.path.join(APP_DIR, "_internal"))
    return _dedupe_paths(roots)


def _find_posix_update_helper() -> Optional[str]:
    """Return the full path of the bundled POSIX update helper, or None."""
    for root in _posix_helper_search_roots():
        candidate = os.path.join(root, POSIX_UPDATE_HELPER_NAME)
        try:
            if os.path.isfile(candidate):
                return candidate
        except Exception:
            continue
    return None


def is_update_supported() -> bool:
    if not getattr(sys, "frozen", False):
        return False
    platform = current_platform()
    if platform == "windows":
        return os.path.isfile(os.path.join(APP_DIR, WINDOWS_UPDATE_HELPER_NAME))
    if platform in ("macos", "linux"):
        if platform == "macos" and not _macos_app_bundle_root():
            return False
        return _find_posix_update_helper() is not None
    return False


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_zip(zip_path: str, dest_dir: str) -> None:
    # macOS: the release zip is a ditto archive of a signed .app whose
    # Python.framework relies on symlinks (Versions/Current etc.).
    # zipfile.extractall writes symlink entries as REGULAR FILES, which
    # flattens the framework and makes codesign report "code object is not
    # signed at all / In subcomponent ... Python.framework" on a perfectly
    # good download. Use ditto (symlink- and resource-fork-aware, always
    # present at /usr/bin/ditto) to extract on macOS instead.
    if sys.platform == "darwin":
        ditto = "/usr/bin/ditto"
        if os.path.isfile(ditto):
            proc = subprocess.run(
                [ditto, "-x", "-k", zip_path, dest_dir],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                return
            log.warning(
                "ditto extraction failed (%s); falling back to zipfile",
                (proc.stderr or "").strip(),
            )
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest_dir)


def _extract_archive(archive_path: str, dest_dir: str) -> None:
    """Extract a release asset (.zip on Windows/macOS, .tar.gz on Linux)."""
    lower = archive_path.lower()
    if lower.endswith(".zip"):
        _extract_zip(archive_path, dest_dir)
    elif lower.endswith(".tar.gz") or lower.endswith(".tgz"):
        with tarfile.open(archive_path, "r:gz") as tf:
            tf.extractall(dest_dir)
    else:
        raise ValueError(_("Unsupported update archive type: {type}").format(type=os.path.basename(archive_path)))


def _find_staging_root(extract_dir: str) -> str:
    entries = [e for e in os.listdir(extract_dir) if e and not e.startswith(".")]
    if len(entries) == 1:
        candidate = os.path.join(extract_dir, entries[0])
        if os.path.isdir(candidate):
            return candidate
    return extract_dir


def _find_macos_app_staging(extract_dir: str) -> Optional[str]:
    """Locate the extracted ``*.app`` bundle (ditto archives may add __MACOSX)."""
    for entry in sorted(os.listdir(extract_dir)):
        if entry.endswith(".app"):
            candidate = os.path.join(extract_dir, entry)
            if os.path.isdir(candidate):
                return candidate
    return None


def _find_linux_staging(extract_dir: str) -> Optional[str]:
    """Locate the extracted install dir (the tarball packs a top-level ``BlindRSS/``)."""
    candidate = os.path.join(extract_dir, "BlindRSS")
    if os.path.isdir(candidate) and os.path.isfile(os.path.join(candidate, "BlindRSS")):
        return candidate
    root = _find_staging_root(extract_dir)
    if os.path.isfile(os.path.join(root, "BlindRSS")):
        return root
    return None


# Get-AuthenticodeSignature statuses a pinned signer thumbprint may override:
# the self-signed release certificate chains to an untrusted root.
_PINNABLE_SIGNATURE_STATUSES = frozenset({"unknownerror", "nottrusted"})


def _verify_authenticode_signature(exe_path: str, allowed_thumbprints: Iterable[str]) -> Tuple[bool, str]:
    allowed = set(_normalize_thumbprints(allowed_thumbprints))
    # StatusMessage is localized, PowerShell writes the console (OEM) code page
    # and Python's default decoding is ANSI. On non-English Windows that broke
    # decoding and rejected every update, so use UTF-8 on both sides. Set it
    # before 'Stop' so a host that refuses the change still reports the result.
    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;"
        "$ErrorActionPreference = 'Stop';"
        "Import-Module Microsoft.PowerShell.Security -ErrorAction SilentlyContinue;"
        f"$sig = Get-AuthenticodeSignature -FilePath {_ps_single_quote(exe_path)};"
        "$subject = if ($sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { '' };"
        "$thumb = if ($sig.SignerCertificate) { $sig.SignerCertificate.Thumbprint } else { '' };"
        "$out = @{Status=$sig.Status.ToString(); StatusMessage=$sig.StatusMessage; Subject=$subject; Thumbprint=$thumb};"
        "$out | ConvertTo-Json -Compress"
    )

    last_error = ""
    for powershell_exe in _powershell_executables():
        try:
            proc = subprocess.run(
                [powershell_exe, "-NoProfile", "-Command", ps_script],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                # The app is windowed, so PowerShell would open a console window
                # that can take focus from a screen reader.
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception as e:
            last_error = f"{powershell_exe}: {e}"
            continue

        stdout = (proc.stdout or "").strip()
        if proc.returncode != 0:
            msg = (proc.stderr or "").strip() or stdout or "Unknown error"
            last_error = f"{powershell_exe}: {msg}"
            continue

        if not stdout:
            last_error = f"{powershell_exe}: no Authenticode data"
            continue
        try:
            data = json.loads(stdout)
        except Exception as e:
            last_error = f"{powershell_exe}: invalid Authenticode data: {e}"
            continue

        status = str(data.get("Status") or "").strip()
        status_msg = str(data.get("StatusMessage") or "").strip()
        thumbprint = _normalize_thumbprint(data.get("Thumbprint"))
        if status.lower() == "valid":
            # Cryptographically valid signature. If a trusted-thumbprint allowlist
            # is configured, the signer thumbprint must be in it -- otherwise any
            # binary signed by any certificate chaining to a trusted root would be
            # accepted. With no allowlist configured, accept the valid signature.
            if allowed and thumbprint not in allowed:
                suffix = (
                    _(" (thumbprint {thumbprint})").format(thumbprint=thumbprint) if thumbprint else ""
                ) + "."
                return False, _("Update is signed but not by a trusted certificate{suffix}").format(suffix=suffix)
            return True, ""
        # Status is not 'Valid' (e.g. an untrusted root for a self-signed cert):
        # accept only if the signer thumbprint is explicitly pinned in the allowlist,
        # and only for trust-chain statuses. A tampered file (HashMismatch) still
        # reports its original signer, so a pin alone must not accept it.
        if thumbprint and thumbprint in allowed and status.lower() in _PINNABLE_SIGNATURE_STATUSES:
            return True, ""
        message = _("Signature check failed: {status}").format(
            status=f"{status} {status_msg}".strip()
        )
        if thumbprint:
            message += _(" (thumbprint {thumbprint})").format(thumbprint=thumbprint)
        return False, message

    if last_error:
        return False, _("Authenticode verification failed: {error}").format(error=last_error)
    return False, _("Authenticode verification failed: PowerShell was not found.")


def _launch_update_helper(
    helper_path: str,
    parent_pid: int,
    install_dir: str,
    staging_root: str,
    temp_root: Optional[str] = None,
    debug_mode: bool = False,
    show_log: bool = False,
    installer_path: Optional[str] = None,
) -> Tuple[bool, str]:
    try:
        helper_cwd = None
        try:
            helper_cwd = os.path.dirname(helper_path)
        except Exception:
            helper_cwd = None

        # Never set the working directory to the install folder, otherwise Windows can
        # refuse to move/rename it during the swap (current-directory handle lock).
        if not helper_cwd or not os.path.isdir(helper_cwd):
            helper_cwd = tempfile.gettempdir()

        # Always launch the updater hidden (debug_mode intentionally ignored).
        # The helper writes a log file for failures, and a visible cmd.exe can
        # keep the install locked after the update has completed.
        creationflags = 0
        startupinfo = None
        breakaway_flag = 0
        if sys.platform == "win32":
            create_no_window = 0x08000000  # CREATE_NO_WINDOW
            create_new_process_group = 0x00000200
            breakaway_flag = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
            creationflags = create_no_window | create_new_process_group | breakaway_flag
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0

        cmd = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", helper_path]
        if installer_path:
            cmd.extend(
                [
                    "--installer",
                    str(parent_pid),
                    install_dir,
                    installer_path,
                    temp_root or "",
                ]
            )
            if show_log:
                cmd.append("show")
        else:
            cmd.extend([str(parent_pid), install_dir, staging_root, EXE_NAME])
            if temp_root:
                cmd.append(temp_root)
            elif show_log:
                cmd.append("")
            if show_log:
                cmd.append("show")
        try:
            subprocess.Popen(
                cmd,
                cwd=helper_cwd,
                creationflags=creationflags,
                startupinfo=startupinfo,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True
            )
        except Exception:
            if sys.platform == "win32" and breakaway_flag:
                retry_flags = creationflags & ~breakaway_flag
                subprocess.Popen(
                    cmd,
                    cwd=helper_cwd,
                    creationflags=retry_flags,
                    startupinfo=startupinfo,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True
                )
            else:
                raise

        return True, ""
    except Exception as e:
        return False, _("Failed to start update helper: {error}").format(error=e)


def _copy_windows_update_helper(helper_path: str) -> str:
    """Copy the helper outside the work root it must delete on success.

    The batch helper cannot synchronously remove a temp root that contains the
    running batch file.  A uniquely named system-temp copy lets the helper make
    removal of the download/extraction root its final synchronous success step;
    the batch then uses its synchronous self-delete epilogue for this tiny copy.
    """
    fd, helper_copy = tempfile.mkstemp(
        prefix="BlindRSS_update_helper_",
        suffix=".bat",
        dir=tempfile.gettempdir(),
    )
    os.close(fd)
    try:
        shutil.copy2(helper_path, helper_copy)
    except Exception:
        try:
            os.remove(helper_copy)
        except OSError:
            pass
        raise
    return helper_copy


def _make_update_temp_root(install_dir: str) -> str:
    """Create a temp working directory for updates.

    Prefer a staging directory on the same drive as the install directory to avoid
    cross-volume moves (which can fail for batch scripts or be very slow).
    """
    install_dir = os.path.abspath(str(install_dir or ""))
    try:
        parent = os.path.dirname(install_dir)
    except Exception:
        parent = ""

    candidates: list[str] = []
    if parent:
        candidates.append(os.path.join(parent, "_BlindRSS_update_tmp"))

    for base in candidates:
        try:
            os.makedirs(base, exist_ok=True)
            # Basic writability probe (some locations exist but are not writable).
            probe = os.path.join(base, f".probe_{os.getpid()}_{int(time.time())}")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
            return tempfile.mkdtemp(prefix="BlindRSS_update_", dir=base)
        except Exception:
            continue

    return tempfile.mkdtemp(prefix="BlindRSS_update_")


def _safe_remove_dir(path: str, install_dir: str, reason: str) -> None:
    if not path:
        return
    try:
        full_path = os.path.realpath(path)
    except Exception:
        return
    if not os.path.isdir(full_path):
        return

    try:
        install_path = os.path.realpath(install_dir)
    except Exception:
        install_path = install_dir

    install_norm = os.path.normcase(install_path)
    target_norm = os.path.normcase(full_path)
    if target_norm in (install_norm, os.path.normcase(os.path.dirname(install_path))):
        return
    if target_norm == os.path.normcase(os.path.abspath(os.sep)):
        return

    try:
        shutil.rmtree(full_path)
        log.info("Removed update artifact (%s): %s", reason, full_path)
    except Exception as e:
        log.debug("Failed to remove update artifact (%s): %s", reason, e)


def _update_artifact_is_stale(path: str, minimum_age_seconds: float) -> bool:
    """Return True only when an update artifact is safely old enough to reap.

    Missing/unreadable timestamps fail closed.  The helper owns fresh artifacts,
    and deleting one while its restarted app is starting can interrupt the batch
    file itself or erase the only recovery backup from a failed update.
    """
    try:
        modified_at = float(os.path.getmtime(path))
        age = max(0.0, time.time() - modified_at)
        return age >= max(0.0, float(minimum_age_seconds))
    except Exception:
        return False


def cleanup_update_artifacts(install_dir: Optional[str] = None) -> None:
    """Remove stale update folders without racing a detached update helper.

    A successful helper removes its backup and temp root itself.  Startup only
    reaps abandoned temp roots after a day and failed-update recovery backups
    after 30 days, preserving both the running helper and a useful safety copy.
    """
    if not getattr(sys, "frozen", False):
        return

    install_dir = os.path.abspath(install_dir or APP_DIR)
    parent_dir = os.path.dirname(install_dir)
    install_base = os.path.basename(install_dir).lower()

    for path in glob.glob(f"{install_dir}_backup_*"):
        base = os.path.basename(path).lower()
        if (
            base.startswith(f"{install_base}_backup_")
            and _update_artifact_is_stale(path, _UPDATE_BACKUP_STALE_SECONDS)
        ):
            _safe_remove_dir(path, install_dir, "backup")

    # Temp parents: next to the install dir, and (macOS) next to the .app
    # bundle, where download_and_apply_update anchors its working dir.
    tmp_parent_dirs = [parent_dir]
    bundle_root = _macos_app_bundle_root()
    if bundle_root:
        tmp_parent_dirs.append(os.path.dirname(bundle_root))
    for tmp_parent in dict.fromkeys(tmp_parent_dirs):
        update_tmp_parent = os.path.join(tmp_parent, "_BlindRSS_update_tmp")
        try:
            if os.path.isdir(update_tmp_parent):
                for entry in os.listdir(update_tmp_parent):
                    candidate = os.path.join(update_tmp_parent, entry)
                    if (
                        entry.startswith("BlindRSS_update_")
                        and _update_artifact_is_stale(
                            candidate, _UPDATE_TEMP_STALE_SECONDS
                        )
                    ):
                        _safe_remove_dir(candidate, install_dir, "temp")
                if not os.listdir(update_tmp_parent):
                    _safe_remove_dir(update_tmp_parent, install_dir, "temp parent")
        except Exception as e:
            log.debug("Failed to clean update temp parent: %s", e)

    try:
        temp_dir = tempfile.gettempdir()
        for entry in os.listdir(temp_dir):
            candidate = os.path.join(temp_dir, entry)
            if (
                entry.startswith("BlindRSS_update_")
                and _update_artifact_is_stale(
                    candidate, _UPDATE_TEMP_STALE_SECONDS
                )
            ):
                _safe_remove_dir(candidate, install_dir, "temp")
    except Exception as e:
        log.debug("Failed to clean system temp updates: %s", e)


UPDATE_CANCELED_MESSAGE = "Update canceled."


def download_and_apply_update(info: UpdateInfo, debug_mode: bool = False, progress_cb=None) -> Tuple[bool, str]:
    """Download, verify, and stage an update.

    progress_cb(phase: str, fraction: Optional[float]) is called as work proceeds;
    `fraction` is 0..1 for the download and None for indeterminate phases. If the
    callback returns False, the update is aborted and UPDATE_CANCELED_MESSAGE is
    returned. Any callback exception is ignored so progress reporting can never
    break an update.
    """
    def report(phase: str, fraction) -> bool:
        if progress_cb is None:
            return True
        try:
            result = progress_cb(phase, fraction)
            return result is None or bool(result)
        except Exception:
            return True

    if not is_update_supported():
        return False, _("Auto-update is not available for this build.")

    platform = current_platform()
    install_dir = APP_DIR

    # The temp/staging dir must live OUTSIDE the tree the helper swaps. On
    # macOS APP_DIR is Contents/MacOS inside the .app: staging there would be
    # carried away by the helper's backup move of the old bundle before the
    # staged copy is applied, failing every update. Anchor it to the bundle
    # path so the working dir lands next to BlindRSS.app instead.
    temp_anchor = install_dir
    if platform == "macos":
        bundle_root = _macos_app_bundle_root()
        if bundle_root:
            temp_anchor = bundle_root

    temp_root = _make_update_temp_root(temp_anchor)
    archive_path = os.path.join(temp_root, info.asset_name)
    extract_dir = os.path.join(temp_root, "extract")
    os.makedirs(extract_dir, exist_ok=True)

    # --- Download (common to all platforms) -----------------------------------
    # A transient Forgejo 503 must not read as "the update is broken": retry, and
    # fall back to the API asset URL, before giving up.  The user hears each
    # retry, so a slow attempt never looks like a frozen dialog.
    def _announce_retry(attempt: int, delay: float, _error: str) -> None:
        if not report(
            _("Download failed; retrying (attempt {attempt})…").format(attempt=attempt + 1),
            None,
        ):
            raise _UpdateCanceled()

    candidates = _asset_url_candidates(None, info.download_url, *info.download_fallback_urls)
    try:
        resp, err = _get_with_retry(
            candidates, timeout=30, stream=True, on_retry=_announce_retry
        )
        if resp is None:
            raise RuntimeError(err or "")
        resp.raise_for_status()
        try:
            total = int(resp.headers.get("Content-Length") or 0)
        except Exception:
            total = 0
        downloaded = 0
        if not report(_("Downloading update…"), 0.0):
            return False, UPDATE_CANCELED_MESSAGE
        with open(archive_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 512):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    fraction = (downloaded / total) if total > 0 else None
                    if not report(_("Downloading update…"), fraction):
                        return False, UPDATE_CANCELED_MESSAGE
    except _UpdateCanceled:
        return False, UPDATE_CANCELED_MESSAGE
    except Exception as e:
        detail = str(e).strip()
        if detail:
            return False, _(
                "Failed to download update: {error}. Forgejo may be temporarily "
                "unavailable; please try again in a few minutes."
            ).format(error=detail)
        return False, _(
            "Failed to download update. Forgejo may be temporarily unavailable; "
            "please try again in a few minutes."
        )

    report(_("Verifying download…"), None)
    digest = _sha256_file(archive_path)
    if digest.lower() != info.sha256.lower():
        return False, _("Downloaded update failed SHA-256 verification.")

    if platform == "windows" and info.asset_kind == "installer":
        return _apply_windows_installer(
            info,
            install_dir,
            temp_root,
            archive_path,
            debug_mode,
            report,
        )

    report(_("Extracting update…"), None)
    try:
        _extract_archive(archive_path, extract_dir)
    except Exception as e:
        return False, _("Failed to extract update: {error}").format(error=e)

    # --- Platform-specific verification + apply --------------------------------
    if platform == "windows":
        return _apply_windows(info, install_dir, temp_root, extract_dir, debug_mode, report)
    if platform == "macos":
        return _apply_macos(install_dir, temp_root, extract_dir, report)
    if platform == "linux":
        return _apply_linux(install_dir, temp_root, extract_dir, report)
    return False, _("Auto-update is not supported on this platform ({platform}).").format(platform=sys.platform)


def _apply_windows(info, install_dir, temp_root, extract_dir, debug_mode, report) -> Tuple[bool, str]:
    staging_root = _find_staging_root(extract_dir)
    exe_path = os.path.join(staging_root, EXE_NAME)
    if not os.path.isfile(exe_path):
        return False, _("Update package is missing {name}.").format(name=EXE_NAME)

    # Prefer the helper delivered by the target release.  Otherwise a client
    # always updates with its OLD helper, so a helper fix cannot repair the very
    # update that delivers it (the v1.124.1 -> v1.127.7 yt-dlp lock failure).
    # Keep the installed helper as a compatibility fallback for older archives.
    staged_helper_path = os.path.join(staging_root, WINDOWS_UPDATE_HELPER_NAME)
    installed_helper_path = os.path.join(install_dir, WINDOWS_UPDATE_HELPER_NAME)
    helper_path = (
        staged_helper_path
        if os.path.isfile(staged_helper_path)
        else installed_helper_path
    )
    if not os.path.isfile(helper_path):
        return False, _("{name} is missing from the install directory.").format(
            name=WINDOWS_UPDATE_HELPER_NAME
        )

    report(_("Verifying signature…"), None)
    ok, msg = _verify_authenticode_signature(exe_path, info.signing_thumbprints)
    if not ok:
        return False, msg

    report(_("Preparing restart…"), None)

    try:
        helper_run_path = _copy_windows_update_helper(helper_path)
    except Exception as e:
        return False, _("Failed to start update helper: {error}").format(error=e)

    show_log = False
    try:
        raw_show = os.environ.get("BLINDRSS_UPDATE_SHOW_WINDOW", "0")
        if str(raw_show).strip().lower() in ("1", "true", "yes", "on"):
            show_log = True
    except Exception:
        show_log = False
    if debug_mode:
        show_log = False

    ok, msg = _launch_update_helper(
        helper_run_path,
        os.getpid(),
        install_dir,
        staging_root,
        temp_root=temp_root,
        debug_mode=debug_mode,
        show_log=show_log,
    )
    if not ok:
        try:
            os.remove(helper_run_path)
        except OSError:
            pass
        return False, msg

    return True, _("Update prepared. The app will restart after it exits.")


def _apply_windows_installer(
    info,
    install_dir,
    temp_root,
    installer_path,
    debug_mode,
    report,
) -> Tuple[bool, str]:
    helper_path = os.path.join(install_dir, WINDOWS_UPDATE_HELPER_NAME)
    if not os.path.isfile(helper_path):
        return False, _("{name} is missing from the install directory.").format(name=WINDOWS_UPDATE_HELPER_NAME)
    if not os.path.isfile(installer_path):
        return False, _("Downloaded Windows installer is missing.")

    report(_("Verifying signature…"), None)
    ok, msg = _verify_authenticode_signature(installer_path, info.signing_thumbprints)
    if not ok:
        return False, msg

    report(_("Preparing restart…"), None)
    try:
        helper_run_path = _copy_windows_update_helper(helper_path)
    except Exception as e:
        return False, _("Failed to start update helper: {error}").format(error=e)

    show_log = False
    try:
        raw_show = os.environ.get("BLINDRSS_UPDATE_SHOW_WINDOW", "0")
        if str(raw_show).strip().lower() in ("1", "true", "yes", "on"):
            show_log = True
    except Exception:
        show_log = False
    if debug_mode:
        show_log = False

    ok, msg = _launch_update_helper(
        helper_run_path,
        os.getpid(),
        install_dir,
        "",
        temp_root=temp_root,
        debug_mode=debug_mode,
        show_log=show_log,
        installer_path=installer_path,
    )
    if not ok:
        try:
            os.remove(helper_run_path)
        except OSError:
            pass
        return False, msg
    return True, _("Installer update prepared. The app will restart after it exits.")


def _verify_macos_codesign(app_path: str) -> Tuple[bool, str]:
    """Best-effort signature check for the staged .app.

    macOS builds are ad-hoc signed (not notarized), so we only confirm the
    signature is structurally valid when ``codesign`` is available; we never block
    the update if the tool is missing.
    """
    codesign = shutil.which("codesign")
    if not codesign:
        return True, ""
    try:
        proc = subprocess.run(
            [codesign, "--verify", "--deep", "--strict", app_path],
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception:
        return True, ""
    if proc.returncode == 0:
        return True, ""
    return False, _("Update signature verification failed: {error}").format(error=(proc.stderr or proc.stdout).strip())


def _apply_macos(install_dir, temp_root, extract_dir, report) -> Tuple[bool, str]:
    bundle_root = _macos_app_bundle_root()
    if not bundle_root:
        return False, _("Could not locate the running .app bundle to update.")

    helper_path = _find_posix_update_helper()
    if not helper_path:
        return False, _("{name} is missing from the app bundle.").format(name=POSIX_UPDATE_HELPER_NAME)

    staging_app = _find_macos_app_staging(extract_dir)
    if not staging_app:
        return False, _("Update package does not contain a BlindRSS.app bundle.")
    if not os.path.isfile(os.path.join(staging_app, "Contents", "MacOS", "BlindRSS")):
        return False, _("Update package .app is missing its executable.")

    report(_("Verifying signature…"), None)
    ok, msg = _verify_macos_codesign(staging_app)
    if not ok:
        return False, msg

    report(_("Preparing restart…"), None)
    return _launch_posix_helper(
        helper_path,
        "macos",
        install_target=bundle_root,
        staging_root=staging_app,
        relaunch_path=bundle_root,
        temp_root=temp_root,
    )


def _apply_linux(install_dir, temp_root, extract_dir, report) -> Tuple[bool, str]:
    helper_path = _find_posix_update_helper()
    if not helper_path:
        return False, _("{name} is missing from the install directory.").format(name=POSIX_UPDATE_HELPER_NAME)

    staging_dir = _find_linux_staging(extract_dir)
    if not staging_dir:
        return False, _("Update package is missing the BlindRSS executable.")

    report(_("Preparing restart…"), None)
    return _launch_posix_helper(
        helper_path,
        "linux",
        install_target=install_dir,
        staging_root=staging_dir,
        relaunch_path=os.path.join(install_dir, "BlindRSS"),
        temp_root=temp_root,
    )


def _launch_posix_helper(
    helper_path: str,
    platform: str,
    *,
    install_target: str,
    staging_root: str,
    relaunch_path: str,
    temp_root: Optional[str] = None,
) -> Tuple[bool, str]:
    """Launch the POSIX update helper detached so it outlives this process."""
    try:
        # Run the helper from a temp copy so swapping the install target can't
        # delete it mid-run.
        helper_run = helper_path
        if temp_root:
            try:
                helper_temp = os.path.join(temp_root, POSIX_UPDATE_HELPER_NAME)
                shutil.copy2(helper_path, helper_temp)
                os.chmod(helper_temp, 0o755)
                helper_run = helper_temp
            except Exception:
                helper_run = helper_path

        cmd = [
            "/bin/sh",
            helper_run,
            str(os.getpid()),
            platform,
            install_target,
            staging_root,
            relaunch_path,
        ]
        if temp_root:
            cmd.append(temp_root)

        # Detach into a new session (POSIX-only) so the helper survives app exit.
        subprocess.Popen(
            cmd,
            cwd=tempfile.gettempdir(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
        return True, _("Update prepared. The app will restart after it exits.")
    except Exception as e:
        return False, _("Failed to start update helper: {error}").format(error=e)

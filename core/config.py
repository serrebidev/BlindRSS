# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import copy
import json
import os
import shutil
import sys
import time
import logging
from functools import lru_cache
from core.i18n import _

log = logging.getLogger(__name__)

# Install directory (where the executable or source checkout lives). For the
# Windows installer this is Program Files (read-only without elevation), and on
# macOS frozen builds it is inside the .app bundle, which gets replaced on
# upgrade — that is why mutable data lives in a separate user-data path.
if getattr(sys, 'frozen', False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _user_data_dir() -> str:
    """OS-appropriate per-user data directory for BlindRSS."""
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "BlindRSS")


USER_DATA_DIR = _user_data_dir()

CONFIG_FILENAME = "config.json"
WINDOWS_INSTALL_MARKER = ".windows-installed"
APP_CONFIG_PATH = os.path.join(APP_DIR, CONFIG_FILENAME)
USER_CONFIG_PATH = os.path.join(USER_DATA_DIR, CONFIG_FILENAME)

# Active config path resolved at ConfigManager init. Defaults to APP_DIR until then.
CONFIG_FILE = APP_CONFIG_PATH


def is_windows_installed_build() -> bool:
    """Return True for the Program Files Windows installer distribution."""
    return bool(
        sys.platform.startswith("win")
        and getattr(sys, "frozen", False)
        and os.path.isfile(os.path.join(APP_DIR, WINDOWS_INSTALL_MARKER))
    )


def _default_config_location() -> str:
    """Default storage location for fresh installs."""
    if is_windows_installed_build():
        return "user_data"
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        return "user_data"
    return "app_folder"


def _path_for_location(location: str) -> str:
    return USER_CONFIG_PATH if location == "user_data" else APP_CONFIG_PATH


@lru_cache(maxsize=1)
def _windows_downloads_dir() -> str:
    """Current user's Downloads folder, honoring relocation (OneDrive, other drive).

    The Downloads folder is a Windows "known folder" that can be moved off the
    user profile, so query the shell API / registry rather than assuming
    ``~\\Downloads``.
    """
    # 1. Known Folders API -- authoritative; handles redirection/localization.
    try:
        import ctypes

        class _GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_ulong),
                ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        # FOLDERID_Downloads {374DE290-123F-4565-9164-39C4925E467B}
        folder_id = _GUID(
            0x374DE290,
            0x123F,
            0x4565,
            (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B),
        )
        path_ptr = ctypes.c_wchar_p()
        hr = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0, None, ctypes.byref(path_ptr)
        )
        try:
            if hr == 0 and path_ptr.value:
                return str(path_ptr.value)
        finally:
            if path_ptr.value:
                ctypes.windll.ole32.CoTaskMemFree(path_ptr)
    except Exception:
        log.debug("SHGetKnownFolderPath for Downloads failed", exc_info=True)

    # 2. Registry fallback (resolved path stored under "Shell Folders").
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
            if value:
                return os.path.expandvars(str(value))
    except Exception:
        log.debug("Registry lookup for Downloads folder failed", exc_info=True)

    # 3. Last resort: the conventional location under the user profile.
    return os.path.join(os.path.expanduser("~"), "Downloads")


def _default_download_dir() -> str:
    if is_windows_installed_build():
        # Program Files installs put episode downloads under the user's Downloads
        # folder (in a BlindRSS subfolder), not the roaming data dir. Users can
        # still pick any other folder in Settings.
        return os.path.join(_windows_downloads_dir(), "BlindRSS")
    return os.path.join(APP_DIR, "podcasts")


DEFAULT_CONFIG = {
    # Article-list columns: order + visibility. None = the built-in default
    # layout (see core.article_columns.default_layout); a saved value is a list
    # of {"key", "visible"}. Feeds may override this via feed_settings["columns"].
    "article_columns": None,
    "max_downloads": 32,
    "auto_download_podcasts": False,
    "auto_download_period": "unlimited",
    # Podcast feeds are automatically expanded from deduplicated Wayback RSS
    # snapshots. The ordinary feed list receives the recovered episodes; the
    # archive dialog is only a status/retry/batch-download surface.
    "podcast_archive_enabled": True,
    "podcast_archive_max_snapshots": 5000,
    "podcast_archive_rescan_days": 30,
    "refresh_interval": 300,  # seconds
    # News publisher discovery (Feed > Find a Podcast or RSS Feed).
    "discovery_country": "CA",  # ISO country code for Google News / catalogue filtering
    "discovery_language": "en",  # language code paired with discovery_country
    "discovery_city": "",  # manual local-news city (no GPS); e.g. "Maple Ridge"
    "discovery_region": "",  # province/state for local news; e.g. "BC"
    "newsapi_api_key": "",  # optional NewsAPI.org key for publisher discovery
    "thenewsapi_api_key": "",  # optional The News API token for publisher discovery
    # How long Stop Refresh keeps the periodic refresh loop quiet. Without a
    # pause, a short refresh_interval starts another batch seconds after the
    # user stopped one, so "Stop Refresh" appears to do nothing. Any refresh the
    # user asks for (Refresh Feeds, a feed, a category) lifts it immediately.
    "refresh_stop_pause_seconds": 300,
    # Refresh is network-bound (worker threads mostly block on sockets), so the
    # ceiling can go well above what CPU-bound parallelism would tolerate. Actual
    # effective values are further adapted to CPU tier and clamped per host --
    # see _compute_refresh_limits in providers/local.py.
    "max_concurrent_refreshes": 16,
    "miniflux_targeted_refresh_workers": 8,
    "per_host_max_connections": 4,
    "feed_timeout_seconds": 15,
    "feed_retry_attempts": 1,
    # After every normal HTTP/TLS retry has failed (or returned a non-feed),
    # make one serialized SeleniumBase UC/CDP attempt in a real browser. This
    # is intentionally last-resort: first use may download Chrome-for-Testing
    # into the per-user data directory when Google Chrome is not installed.
    "browser_feed_fallback_enabled": True,
    "browser_feed_fallback_timeout_seconds": 90,
    "playback_resolve_timeout_s": 4.0,
    "active_provider": "local",
    "debug_mode": False,
    "refresh_on_startup": True,
    # Max recent videos to pull when a YouTube search URL is subscribed as a feed.
    "youtube_search_max_items": 30,
    # Groups.io public feeds/topics require no account.  An optional API key
    # makes complete large/member-only topic retrieval reliable and is stored
    # only in the user's local config.json.
    "groups_io_api_key": "",
    "groups_io_search_max_items": 100,
    # GitHub pull request / issue / commit pages are rebuilt from the public
    # REST API (core.github_source), which allows 60 requests an hour per IP
    # anonymously. An optional personal access token raises that to 5000 and is
    # what private repositories need; stored only in the local config.json.
    "github_token": "",
    # Google Groups retired RSS. The current web conversation list exposes up
    # to 30 recent topics per response; keep the cap configurable for future
    # server-side expansion without treating the HTML page as an RSS document.
    "google_groups_max_items": 30,
    # When true, adult sites are added to the Video Search site list (still opt-in
    # per search — the user must select them). When false, they never appear.
    "enable_adult_search": False,
    # Max items to enumerate for SoundCloud/Mixcloud user & playlist feeds (which
    # have no native RSS and are listed via yt-dlp / the Mixcloud API on refresh).
    "audio_listing_max_items_initial": 80,
    "audio_listing_max_items_refresh": 40,
    # Optional Netscape-format cookies.txt for yt-dlp. Needed to use cookies from
    # Chromium browsers (Brave/Chrome/Edge) on Windows, whose App-Bound Encryption
    # (yt-dlp #10927) blocks --cookies-from-browser. Export from the browser, then
    # set this path. When set, it is tried before browser-cookie extraction.
    "ytdlp_cookies_file": "",
    # When true, BlindRSS watches Downloads for freshly exported Netscape
    # cookies.txt files. YouTube/Google jars are copied to the yt-dlp cookie
    # file, while all valid jars are merged into the per-site HTTP cookie jar.
    # See core/cookies_import.py and core/site_cookies.py.
    "auto_import_browser_cookies": True,
    # Explicit consent for reading session cookies directly from installed
    # browsers. This key deliberately replaces the legacy default-on
    # ``auto_import_installed_browser_cookies`` preference so upgrading users
    # must make a fresh choice before BlindRSS can request Windows elevation.
    # A denied or failed elevation clears this consent to prevent prompt loops.
    # See core/site_cookies.auto_import_installed_browser_cookies.
    "installed_browser_cookie_import_enabled": False,
    # Internal: {profile dir/cookie db: mtime} for the full-browser cookie
    # import, so unchanged profiles are not re-read every watcher tick.
    "site_cookies_full_profile_mtimes": {},
    # Internal: when the full-browser harvest last ran. A browser that is open
    # rewrites its cookie database continuously, so the mtime markers above
    # never match and the harvest -- which shadow-copies locked Chromium
    # databases through an elevated helper -- used to repeat every 45 seconds
    # (issue #101). See core/site_cookies.FULL_IMPORT_MIN_INTERVAL_S.
    "site_cookies_full_import_last_run": 0,
    # Internal: mtime of the last cookie export we auto-imported, so the watcher
    # only imports newer exports and never loops on the same file.
    "ytdlp_cookies_last_import_mtime": 0,
    "site_cookies_last_import_mtime": 0,
    # Internal: {profile dir: cookies.sqlite mtime} for the readable-browser
    # clearance import, so unchanged profiles are not re-read every tick.
    "site_cookies_profile_mtimes": {},
    # Which browser BlindRSS identifies itself as (core/user_agents.py). A stale
    # User-Agent is a bot signal on its own, so "auto" claims a browser actually
    # installed on this machine, at its real version. Other values: a built-in
    # preset key ("chrome_windows", "firefox_macos", ...), "installed:<browser>",
    # or "custom" to send user_agent_custom verbatim. Surfaced in
    # Settings > Advanced.
    "user_agent_mode": "auto",
    "user_agent_custom": "",
    # Play YouTube/yt-dlp items by downloading the audio to a local cache first,
    # instead of streaming. Slower to start but works wherever downloads work
    # (some bundled Windows VLC builds cannot stream googlevideo URLs). When off,
    # BlindRSS streams first and auto-falls back to this on a playback failure.
    "youtube_play_via_download": False,
    # YouTube playback cache (core/play_cache.py). Empty dir = default location
    # beside config.json/rss.db; set a folder to relocate it. Cap is enforced by
    # deleting the oldest cached audio first; 0 = unlimited.
    "youtube_play_cache_dir": "",
    "youtube_play_cache_max_mb": 500,
    # SponsorBlock (core/sponsorblock.py): skip crowdsourced segments of these
    # categories in YouTube playback.
    "sponsorblock_enabled": True,
    "sponsorblock_categories": ["sponsor", "selfpromo", "interaction"],
    # YouTube account (core/youtube_account.py). The refresh token is a
    # credential: never log it. known = every channel id sync has seen, so a
    # feed the user deleted is not added back.
    "youtube_account_refresh_token": "",
    "youtube_account_auto_add": True,
    "youtube_account_category": "YouTube",
    "youtube_account_known_channels": [],
    "youtube_account_last_sync": 0.0,
    # Automatic daily backup (core/backup.py). Blank folder = "backups" beside
    # config.json.
    "auto_backup_enabled": False,
    "auto_backup_dir": "",
    "auto_backup_last": 0.0,
    # Optional explicit paths to the media-tool executables. When set, they take
    # priority over auto-detection (PATH, Scoop/Choco/WinGet, portable layouts,
    # etc.). Empty => auto-detect. Surfaced in Settings > Media Player.
    "custom_ffmpeg_path": "",
    "custom_ffprobe_path": "",
    "custom_ytdlp_path": "",
    # When True, article text includes image alt text as "[Image: alt]" so screen
    # readers announce images. Off by default; can be overridden per feed.
    "show_image_alt": False,
    # Article structure markers (core.utils.linearize_structure): preserve
    # structural HTML as screen-reader text lines. Tables ship enabled
    # (v1.100.0 behavior: "Table with N rows..."); headings ("Heading level
    # 2: ..."), list bullets/numbers, and quote markers ("Quote:" ... "End of
    # quote.") are opt-in extras. Marker text stays English by design — the
    # extractor's merge heuristics match it by pattern.
    "article_structure_tables": True,
    "article_structure_headings": False,
    "article_structure_lists": False,
    "article_structure_quotes": False,
    # Show each link's target inline as "text (URL)" and let Enter open the link
    # under the cursor in the reader pane. Opt-in; off keeps the current reader.
    "article_structure_links": False,
    # Render full text as real HTML (links, embedded videos, tweets, images) in
    # an accessible WebView instead of the plain-text reader. Opt-in; off keeps
    # the current plain-text reader as the default. Falls back to plain text when
    # no WebView backend is available. See core.article_html.
    "full_text_rich_view": False,
    # Controls how the local provider handles automatic refreshes:
    # ``cached`` uses validators at startup and later, ``startup_full`` fetches
    # every feed at startup only, and ``always_full`` bypasses validators for
    # every automatic refresh.  The middle option preserves legacy defaults.
    "automatic_feed_refresh_workload": "startup_full",
    # Retained as a downgrade-compatible mirror of ``always_full``.  Old
    # config files with this option set are upgraded to that workload before
    # defaults are merged below.
    "ignore_feed_cache": False,
    "prompt_missing_dependencies_on_startup": True,
    "auto_check_updates": True,
    "install_updates_automatically": False,
    "start_on_windows_login": False,
    "start_in_system_tray": False,
    "sounds_enabled": True,
    "sound_refresh_complete": "sounds/refresh_complete.wav",
    "sound_refresh_error": "sounds/refresh_error.wav",
    "windows_notifications_enabled": False,
    "windows_notifications_include_feed_name": True,
    "windows_notifications_max_per_refresh": 0,  # 0 = unlimited
    "windows_notifications_show_summary_when_capped": True,
    "windows_notifications_excluded_feeds": [],
    # Notify about an article at most once, ever. Notifications are sent per
    # feed during a refresh, so two subscriptions carrying the same story each
    # announced it, and the per-refresh guard only spans a single run, so an
    # entry a provider re-reports as new was announced again later. With this
    # on, notified articles are remembered in notified_article_fingerprints
    # across feeds, runs and restarts.
    "notify_new_articles_once": False,
    # Truncated sha256 fingerprints of already-notified articles, newest last.
    # Keyed by normalized title (id only as fallback) so copies from different
    # feeds match, and hashed so the file stays small and carries no titles or
    # URLs; capped at NOTIFIED_HISTORY_LIMIT entries and pruned oldest-first.
    "notified_article_fingerprints": [],
    "preferred_soundcard": "",  # empty => use current OS default output device
    "skip_silence": True,
    "silence_vad_aggressiveness": 2,  # 0-3 (3 = most aggressive)
    "silence_vad_frame_ms": 30,  # 10, 20, or 30
    "silence_skip_threshold_db": -38.0,  # used only as RMS fallback
    "silence_skip_min_ms": 700,
    "silence_skip_window_ms": 25,
    "silence_skip_padding_ms": 60,
    "silence_skip_merge_gap_ms": 260,
    "silence_skip_resume_backoff_ms": 360,
    "silence_skip_retrigger_backoff_ms": 1400,
    # How far ahead of the listener the silence scan is allowed to run. It then
    # waits, so ffmpeg stops decoding and the scan's CPU cost is spread across
    # playback instead of a full-speed pass over the whole episode at play time.
    # 0 disables pacing (scan the whole file up front, the pre-1.125 behavior).
    "silence_scan_lead_seconds": 300,
    "close_to_tray": True,
    "minimize_to_tray": True,
    "start_maximized": False,
    # System-wide show/hide hotkey for the main window (Windows). Blank = off.
    "global_show_hide_hotkey": "Ctrl+Alt+B",
    "max_cached_views": 15,
    "cache_full_text": False,
    "confirm_article_delete": True,
    # What the Delete action does to a local article. "deleted" = soft delete
    # (tombstone, shown in the Deleted Articles view, restorable); "purge" =
    # remove permanently; "category:<Full / Path>" = move it to that category.
    # A per-feed override (feeds.delete_behavior) takes precedence. See
    # core.filters.parse_delete_behavior.
    "delete_behavior": "deleted",
    "playback_speed": 1.0,
    # Media-player 10-band graphic equalizer (see core.equalizer). Disabled/flat
    # by default so audio is untouched until the user opts in.
    "equalizer": {
        "enabled": False,
        "preamp": 0.0,
        "bands": [0.0] * 10,
        "preset": None,
    },
    # User overrides for editable keyboard shortcuts (see core.shortcuts):
    # {command_id: "Ctrl+Shift+X"} or "" to unbind. Empty = all defaults.
    "keyboard_shortcuts": {},
    # Per-event screen-reader announcement modes (issue #67, see
    # core.announcements): {event_id: "none"|"speech"|"braille"|"both"}. Empty
    # or partial maps fall back to the "both" (speech + Braille) default.
    "announcements": {},
    "volume": 100,
    "volume_step": 5,
    "seek_back_ms": 10000,
    "seek_forward_ms": 10000,
    "resume_playback": True,
    "resume_save_interval_s": 15,
    "resume_back_ms": 10000,
    "resume_min_ms": 0,
    "resume_complete_threshold_ms": 60000,
    "show_player_on_play": False,
    "vlc_network_caching_ms": 1000,
    "vlc_local_proxy_network_caching_ms": 1000,  # keep VLC buffering low for local range-cache proxy
    "vlc_local_proxy_file_caching_ms": 1000,  # keep VLC buffering low for local range-cache proxy
    "range_cache_enabled": False,
    "range_cache_apply_all_hosts": True,  # apply local range-cache proxy to all HTTP(S) hosts
    "range_cache_initial_burst_kb": 8192,  # initial background burst (KB) - 8 MB default
    "range_cache_initial_inline_prefetch_kb": 1024,  # small inline prefetch cushion per seek/read (KB) - 1 MB default
    "range_cache_prefetch_kb": 32768,  # per seek/read; larger reduces round-trips on high latency
    "range_cache_inline_window_kb": 4096,  # max bytes served per VLC request; smaller = lower seek latency
    "range_cache_hosts": [],  # allowlist when range_cache_apply_all_hosts is False
    "range_cache_dir": "",  # empty => use OS temp directory
    "range_cache_background_download": False,  # download ahead in background to make later seeks faster
    "range_cache_background_chunk_kb": 16384,  # chunk size for background download
    "range_cache_debug": False,  # verbose local proxy debug logs (PROXY_DEBUG)
    "downloads_enabled": False,
    "download_path": _default_download_dir(),
    # Stable identifier from core.retention (issue #63) — never a UI label.
    "download_retention": "unlimited",
    # Default yt-dlp download preset; stable identifier from core.download_formats,
    # never a UI label. Only applies to yt-dlp items (YouTube and friends) —
    # direct media files are always saved as published.
    "download_format": "video_best",
    # Maps stable article/media fingerprints to locally downloaded episode files.
    # This lets playback prefer a completed download when the network is offline.
    "downloaded_media": {},
    "article_retention": "unlimited",
    "persistent_searches": [],
    "show_search_field": True,
    # Default expansion state of the feed category tree on launch (issue #33):
    # True = expand all categories/subcategories (legacy behavior); False = start
    # collapsed, showing only top-level categories. Manual expand/collapse during a
    # session is preserved and never overwritten by this setting on UI refreshes.
    "category_tree_default_expanded": True,
    # Collapse articles that share a title down to a single row. Feeds
    # republish, two subscriptions carry the same story, and some providers
    # return one entry under several ids, so the same headline can fill
    # consecutive rows. Applied at display time in _sort_articles_for_display,
    # so it costs nothing while off and needs no tree rebuild when changed.
    "collapse_duplicate_titles": False,
    "search_mode": "title_content",
    # How "Open Article" / Enter opens an article link (issue #31):
    # "default" = OS default browser (current behavior); "custom" = run
    # article_open_command with %1 replaced by the URL. The separate
    # "Open in Default Browser" action always ignores this and uses the OS default.
    "article_open_method": "default",
    "article_open_command": "",
    # Storage location for config.json (and, on next startup, rss.db).
    # "app_folder" = alongside the executable, "user_data" = OS user data folder.
    "data_location": _default_config_location(),
    # Translation (future/experimental feature wiring)
    "translation_enabled": False,
    "translation_provider": "grok",
    "translation_target_language": "en",
    "translation_grok_model": "",
    "translation_grok_api_key": "",
    "translation_groq_model": "",
    "translation_groq_api_key": "",
    "translation_openai_model": "",
    "translation_openai_api_key": "",
    "translation_openrouter_model": "",
    "translation_openrouter_api_key": "",
    "translation_gemini_model": "",
    "translation_gemini_api_key": "",
    "translation_qwen_model": "",
    "translation_qwen_api_key": "",
    # Optional paid CAPTCHA-solving service (2captcha/SolveCaptcha) used only as
    # the last-resort tier when a challenge page defeats both the SeleniumBase
    # UC session and the pydoll Turnstile auto-click. Off by default; the key
    # stays in this local config and is never logged.
    "captcha_solver_enabled": False,
    "captcha_solver_provider": "2captcha",
    "captcha_solver_api_key": "",
    "article_sort_by": "date",
    "article_sort_ascending": False,
    "providers": {
        "local": {
            "feeds": []  # List of feed URLs/data
        },
        "theoldreader": {
            "email": "",
            "password": ""
        },
        "miniflux": {
            "url": "",
            "api_key": ""
        },
        "inoreader": {
            "token": "",
            "app_id": "",
            "app_key": "",
            "refresh_token": "",
            "token_expires_at": 0,
            # Cache subscription/category metadata longer than local RSS providers to avoid
            # exhausting Inoreader's low per-app API quotas during periodic UI refresh checks.
            "metadata_cache_ttl_seconds": 3600,
            # Short-lived per-view article cache to absorb repeated UI paging/selection requests.
            "article_cache_ttl_seconds": 90,
            # stream/contents page size; larger values reduce request count at the expense of payload size.
            "article_request_page_size": 100,
            # Inoreader redirect URIs are typically required to be HTTPS. For localhost callbacks we
            # use an HTTPS URL and complete authorization by pasting the redirected URL back into
            # BlindRSS (no local TLS server needed).
            "redirect_uri": "https://127.0.0.1:18423/inoreader/oauth",
        },
        "bazqux": {
            "email": "",
            "password": ""
        }
    }
}


import threading


def _resolve_config_path() -> tuple[str, str]:
    """
    Decide where config.json should be read from and return (path, location_tag).

    Preference: user_data location if config exists there, else app_folder if
    config exists there, else the OS default location (which may not yet exist).
    """
    if is_windows_installed_build():
        return USER_CONFIG_PATH, "user_data"

    user_exists = os.path.exists(USER_CONFIG_PATH)
    app_exists = os.path.exists(APP_CONFIG_PATH)
    if user_exists and app_exists:
        # Prefer whichever was modified more recently.
        try:
            if os.path.getmtime(USER_CONFIG_PATH) >= os.path.getmtime(APP_CONFIG_PATH):
                return USER_CONFIG_PATH, "user_data"
            return APP_CONFIG_PATH, "app_folder"
        except OSError:
            return USER_CONFIG_PATH, "user_data"
    if user_exists:
        return USER_CONFIG_PATH, "user_data"
    if app_exists:
        return APP_CONFIG_PATH, "app_folder"
    default_loc = _default_config_location()
    return _path_for_location(default_loc), default_loc


def _ensure_parent_dir(path: str) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except Exception:
        pass


def _copy_file_if_missing(source: str, target: str) -> bool:
    """Copy a legacy data file atomically without replacing newer roaming data."""
    if not os.path.isfile(source) or os.path.exists(target):
        return bool(os.path.exists(target))
    _ensure_parent_dir(target)
    temp_target = f"{target}.migrating-{os.getpid()}"
    try:
        shutil.copy2(source, temp_target)
        os.replace(temp_target, target)
        return True
    except Exception:
        log.exception("Failed to migrate user data file from %s to %s", source, target)
        try:
            if os.path.exists(temp_target):
                os.remove(temp_target)
        except Exception:
            pass
        return False


def _copy_tree_missing(source: str, target: str) -> bool:
    """Merge a legacy user-data directory without overwriting roaming files."""
    if not os.path.isdir(source):
        return bool(os.path.isdir(target))
    try:
        os.makedirs(target, exist_ok=True)
        for root, dirs, files in os.walk(source):
            rel = os.path.relpath(root, source)
            dest_root = target if rel == "." else os.path.join(target, rel)
            os.makedirs(dest_root, exist_ok=True)
            for directory in dirs:
                os.makedirs(os.path.join(dest_root, directory), exist_ok=True)
            for filename in files:
                dest_file = os.path.join(dest_root, filename)
                if not os.path.exists(dest_file):
                    shutil.copy2(os.path.join(root, filename), dest_file)
        return True
    except Exception:
        log.exception("Failed to migrate user data directory from %s to %s", source, target)
        return False


def _prepare_windows_installed_data() -> None:
    """Seed roaming storage from a legacy app-folder Windows distribution."""
    if not is_windows_installed_build():
        return
    try:
        os.makedirs(USER_DATA_DIR, exist_ok=True)
    except Exception:
        log.exception("Could not create BlindRSS roaming data directory at %s", USER_DATA_DIR)
        return

    _copy_file_if_missing(APP_CONFIG_PATH, USER_CONFIG_PATH)
    _copy_file_if_missing(
        os.path.join(APP_DIR, "youtube_cookies.txt"),
        os.path.join(USER_DATA_DIR, "youtube_cookies.txt"),
    )
    for dirname in ("podcasts", "ytplay_cache"):
        _copy_tree_missing(
            os.path.join(APP_DIR, dirname),
            os.path.join(USER_DATA_DIR, dirname),
        )


def _path_inside(path: str, parent: str) -> bool:
    try:
        return os.path.commonpath(
            (os.path.abspath(path), os.path.abspath(parent))
        ) == os.path.abspath(parent)
    except (OSError, ValueError, TypeError):
        return False


def _migrate_app_relative_path(value):
    """Copy an app-relative user-data path to roaming storage and return it."""
    raw = str(value or "").strip()
    if not raw or not os.path.isabs(raw) or not _path_inside(raw, APP_DIR):
        return value
    try:
        relative = os.path.relpath(raw, APP_DIR)
    except (OSError, ValueError):
        return value
    target = os.path.join(USER_DATA_DIR, relative)
    if os.path.isdir(raw):
        migrated = _copy_tree_missing(raw, target)
    elif os.path.isfile(raw):
        migrated = _copy_file_if_missing(raw, target)
    else:
        # A configured download/cache directory may not exist yet.
        try:
            os.makedirs(target, exist_ok=True)
            migrated = True
        except Exception:
            migrated = False
    return target if migrated else value


def get_data_dir() -> str:
    """Directory where config.json lives. Currently also the preferred dir for rss.db."""
    return os.path.dirname(CONFIG_FILE) or APP_DIR


class ConfigManager:
    def __init__(self):
        self._lock = threading.Lock()
        # Honor a caller-set CONFIG_FILE (e.g., tests that monkeypatch it).
        current = globals().get("CONFIG_FILE", None)
        standard_paths = {
            os.path.abspath(APP_CONFIG_PATH),
            os.path.abspath(USER_CONFIG_PATH),
        }
        if current and os.path.abspath(current) not in standard_paths:
            self.config_path = current
            self.data_location = "app_folder"
        else:
            _prepare_windows_installed_data()
            self.config_path, self.data_location = _resolve_config_path()
        global CONFIG_FILE
        CONFIG_FILE = self.config_path
        self.config = self.load_config()
        # Make sure the config records its current physical location.
        try:
            if str(self.config.get("data_location", "")) != self.data_location:
                self.config["data_location"] = self.data_location
                self.save_config()
        except Exception:
            log.exception("Failed to record data_location in config")
        try:
            if self._apply_migrations():
                self.save_config()
        except Exception:
            log.exception("Failed to apply config migrations")

    def load_config(self):
        if os.path.exists(self.config_path):
            try:
                with self._lock:
                    with open(self.config_path, 'r', encoding='utf-8') as f:
                        loaded = json.load(f)
                        return self._apply_defaults(loaded)
            except Exception as e:
                log.error(f"Error loading config: {e}")
                # The next save would overwrite the unreadable file with
                # defaults (provider keys included); keep a copy to recover.
                try:
                    shutil.copy2(self.config_path, f"{self.config_path}.corrupt-{int(time.time())}")
                except Exception:
                    log.exception("Could not keep a copy of the unreadable config")
                return copy.deepcopy(DEFAULT_CONFIG)
        return copy.deepcopy(DEFAULT_CONFIG)

    def _apply_defaults(self, cfg: dict) -> dict:
        """
        Merge any missing default keys into an existing config without clobbering
        user settings. Ensures new options (e.g., skip_silence) are present.
        """
        def merge(defaults, target):
            for key, val in defaults.items():
                if isinstance(val, dict):
                    if key not in target or not isinstance(target.get(key), dict):
                        target[key] = {}
                    merge(val, target[key])
                else:
                    target.setdefault(key, val)
        merged = cfg if isinstance(cfg, dict) else {}

        # Preserve the intent of the former boolean setting before the new
        # workload default is merged.  Once a user opens Settings, the dialog
        # writes both values so older BlindRSS builds continue to understand
        # the "always fully refresh" choice.
        if "automatic_feed_refresh_workload" not in merged:
            merged["automatic_feed_refresh_workload"] = (
                "always_full"
                if bool(merged.get("ignore_feed_cache", False))
                else "startup_full"
            )
        merge(DEFAULT_CONFIG, merged)
        return merged

    def _apply_migrations(self) -> bool:
        """
        Apply in-place migrations for older config.json files.

        Returns True if any changes were made.
        """
        cfg = self.config
        if not isinstance(cfg, dict):
            return False

        changed = False

        # v1.49.x: resume_min_ms default changed from 20000ms -> 0ms.
        # Migrate old default values so users get consistent behavior after upgrade.
        try:
            resume_min_ms = cfg.get("resume_min_ms", None)
            if resume_min_ms is not None and int(resume_min_ms) == 20000:
                cfg["resume_min_ms"] = 0
                changed = True
        except (TypeError, ValueError):
            log.warning("Could not migrate 'resume_min_ms' due to invalid value in config.json; leaving it as is.")

        # Issue #63: retention settings used to store the English UI label
        # ("1 week", "Unlimited"); convert to stable identifiers ("1_week",
        # "unlimited") so changing the UI language cannot break them.
        try:
            from core.retention import normalize_retention

            for key in ("article_retention", "download_retention"):
                previous = cfg.get(key)
                if previous is None:
                    continue
                normalized = normalize_retention(previous)
                if normalized != previous:
                    cfg[key] = normalized
                    changed = True
        except Exception:
            log.warning("Could not migrate retention settings; leaving them as is.")

        # v1.63.x+: refresh defaults were tuned multiple times.
        # Only migrate when the values still match a known untouched default set.
        try:
            max_concurrent = cfg.get("max_concurrent_refreshes", None)
            per_host = cfg.get("per_host_max_connections", None)
            feed_retries = cfg.get("feed_retry_attempts", None)
            if max_concurrent is not None and per_host is not None and feed_retries is not None:
                if (int(max_concurrent), int(per_host), int(feed_retries)) in (
                    (10, 4, 5),
                    (12, 4, 5),
                    (6, 2, 5),
                    (3, 1, 5),
                    (8, 2, 1),
                    (6, 2, 1),  # shipped default through v1.73.1, superseded by higher network-bound ceilings
                ):
                    cfg["max_concurrent_refreshes"] = int(DEFAULT_CONFIG["max_concurrent_refreshes"])
                    cfg["per_host_max_connections"] = int(DEFAULT_CONFIG["per_host_max_connections"])
                    cfg["feed_retry_attempts"] = int(DEFAULT_CONFIG["feed_retry_attempts"])
                    changed = True
        except (TypeError, ValueError):
            log.warning(
                "Could not migrate refresh defaults due to invalid values in config.json; leaving them as is."
            )

        if is_windows_installed_build():
            for key in (
                "download_path",
                "youtube_play_cache_dir",
                "range_cache_dir",
                "ytdlp_cookies_file",
            ):
                previous = cfg.get(key)
                migrated = _migrate_app_relative_path(previous)
                if migrated != previous:
                    cfg[key] = migrated
                    changed = True

            downloaded_media = cfg.get("downloaded_media")
            if isinstance(downloaded_media, dict):
                for entry_key, entry in downloaded_media.items():
                    if isinstance(entry, dict):
                        previous = entry.get("path")
                        migrated = _migrate_app_relative_path(previous)
                        if migrated != previous:
                            entry["path"] = migrated
                            changed = True
                    elif isinstance(entry, str):
                        migrated = _migrate_app_relative_path(entry)
                        if migrated != entry:
                            downloaded_media[entry_key] = migrated
                            changed = True

        return bool(changed)

    def save_config(self):
        try:
            with self._lock:
                # Serialize fully before touching the file: json.dump streamed
                # into an already-truncated config.json, so a worker thread
                # mutating the dict mid-dump ("dictionary changed size") or a
                # crash left a half-written file that the next load reset to
                # defaults. Retry the snapshot if another thread races it.
                for attempt in range(3):
                    try:
                        data = json.dumps(self.config, indent=4)
                        break
                    except RuntimeError:
                        if attempt == 2:
                            raise
                _ensure_parent_dir(self.config_path)
                temp_path = f"{self.config_path}.tmp"
                with open(temp_path, 'w', encoding='utf-8') as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temp_path, self.config_path)
        except Exception as e:
            log.error(f"Error saving config: {e}")

    def get(self, key, default=None):
        return self.config.get(key, default)

    def set(self, key, value):
        self.config[key] = value
        self.save_config()

    def get_provider_config(self, provider_name):
        return self.config.get("providers", {}).get(provider_name, {})

    def update_provider_config(self, provider_name, data):
        if "providers" not in self.config:
            self.config["providers"] = {}
        if provider_name not in self.config["providers"]:
            self.config["providers"][provider_name] = {}
        self.config["providers"][provider_name].update(data)
        self.save_config()

    # --- Data location management --------------------------------------------

    def change_data_location(self, new_location: str) -> tuple[bool, str]:
        """
        Move config.json to the requested location and update internal state.

        Returns (ok, message). The DB file is not moved here because it may be
        open; it will be handled on next startup if needed.
        """
        new_location = "user_data" if new_location == "user_data" else "app_folder"
        if is_windows_installed_build() and new_location != "user_data":
            return False, _("Installed Windows builds store data in the User Data Folder.")
        if new_location == self.data_location:
            return True, _("No change.")

        new_path = _path_for_location(new_location)
        old_path = self.config_path

        try:
            _ensure_parent_dir(new_path)
            with self._lock:
                self.config["data_location"] = new_location
                with open(new_path, 'w', encoding='utf-8') as f:
                    json.dump(self.config, f, indent=4)
        except Exception as e:
            log.exception("Failed to write config to new location")
            return False, _("Could not write config at new location: {error}").format(error=e)

        # Remove the old file so future resolution is unambiguous.
        try:
            if os.path.exists(old_path) and os.path.abspath(old_path) != os.path.abspath(new_path):
                os.remove(old_path)
        except Exception:
            log.exception("Failed to remove old config file at %s", old_path)

        self.config_path = new_path
        self.data_location = new_location
        global CONFIG_FILE
        CONFIG_FILE = new_path
        return True, _("Config moved to {path}.").format(path=new_path)

    @staticmethod
    def location_paths() -> dict:
        """Helper for UIs to display the two candidate locations."""
        return {
            "app_folder": APP_CONFIG_PATH,
            "user_data": USER_CONFIG_PATH,
        }

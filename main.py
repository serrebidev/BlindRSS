# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import warnings
# Suppress pkg_resources deprecation noise from webrtcvad immediately
warnings.filterwarnings("ignore", category=UserWarning, message=r"pkg_resources is deprecated as an API.*")
warnings.filterwarnings("ignore", category=UserWarning, module="pkg_resources")

from core.runtime_env import configure_runtime_environment

configure_runtime_environment()

import sys
import multiprocessing
import logging
import os

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
# Silence noisy third-party loggers
logging.getLogger("trafilatura").setLevel(logging.CRITICAL)
logging.getLogger("readability").setLevel(logging.CRITICAL)
log = logging.getLogger(__name__)


# Elevated one-shot helper: derive Chromium v20 cookie master keys as SYSTEM.
# Runs in a separate elevated process (invoked via ShellExecute "runas") and
# must exit before any GUI work begins. See core/chromium_cookies.py.
if "--blindrss-chromium-key-helper" in sys.argv[1:]:
    from core.chromium_cookies import run_key_helper_cli

    sys.exit(run_key_helper_cli(sys.argv[1:]))

if "--blindrss-chromium-vss-copy" in sys.argv[1:]:
    from core.chromium_cookies import run_vss_copy_cli

    sys.exit(run_vss_copy_cli(sys.argv[1:]))

if "--blindrss-elevated-helper" in sys.argv[1:]:
    from core.chromium_cookies import run_elevated_helper_cli

    sys.exit(run_elevated_helper_cli(sys.argv[1:]))

if "--blindrss-runtime-self-test" in sys.argv[1:]:
    from core.runtime_self_test import run_runtime_self_test

    sys.exit(run_runtime_self_test())


def _configure_file_logging(config_manager):
    """Attach a persistent debug log after config has resolved the data directory."""
    try:
        root = logging.getLogger()
        debug_mode = bool(config_manager.get("debug_mode", False))

        for handler in list(root.handlers):
            if getattr(handler, "_blindrss_file_handler", False):
                root.removeHandler(handler)
                try:
                    handler.close()
                except Exception:
                    pass

        if not debug_mode:
            root.setLevel(logging.INFO)
            logging.getLogger("trafilatura").setLevel(logging.CRITICAL)
            logging.getLogger("readability").setLevel(logging.CRITICAL)
            return None

        from logging.handlers import RotatingFileHandler
        from core.config import get_data_dir

        log_dir = get_data_dir()
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "blindrss.log")

        root.setLevel(logging.DEBUG)
        for handler in root.handlers:
            handler.setLevel(logging.DEBUG)

        handler = RotatingFileHandler(
            log_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler._blindrss_file_handler = True
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
        root.addHandler(handler)

        # In debug mode, the file should capture all app/third-party logging that reaches Python logging.
        logging.getLogger("trafilatura").setLevel(logging.NOTSET)
        logging.getLogger("readability").setLevel(logging.NOTSET)
        log.debug("Debug logging to %s", log_path)
        return log_path
    except Exception as e:
        log.error("Failed to configure file logging: %s", e)
        return None

def _rebind_logging_streams():
    root = logging.getLogger()
    for handler in root.handlers:
        if isinstance(handler, logging.StreamHandler):
            handler.setStream(sys.stderr)

def _enable_debug_console(config_manager):
    if not sys.platform.startswith("win"):
        return
    if not bool(config_manager.get("debug_mode", False)):
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        if kernel32.GetConsoleWindow():
            return
        if not kernel32.AllocConsole():
            return
        sys.stdout = open("CONOUT$", "w", buffering=1, encoding="utf-8", errors="replace")
        sys.stderr = open("CONOUT$", "w", buffering=1, encoding="utf-8", errors="replace")
        sys.stdin = open("CONIN$", "r", encoding="utf-8", errors="replace")
        _rebind_logging_streams()
    except Exception as e:
        log.error(f"Failed to open debug console: {e}")

# Essential imports
from core.dependency_check import check_and_install_dependencies, set_user_tool_paths

# A runtime-updated yt_dlp package (downloaded in the background by
# ensure_ytdlp_module_updated) must shadow the frozen-in bundled copy BEFORE
# anything imports yt_dlp; every app import of it is lazy, so doing it here at
# module import time is early enough. No-op for source checkouts (pip-managed).
try:
    from core.dependency_check import prefer_updated_ytdlp_module
    prefer_updated_ytdlp_module()
except Exception:
    pass

import wx
from core.config import ConfigManager
from core.factory import get_provider
from core.i18n import _, ngettext
from core import updater as app_updater
from core import utils
from core import windows_integration
from gui.mainframe import MainFrame
from gui import help_context
from gui import hotkeys as _hotkeys
from core.stream_proxy import get_proxy
from core.range_cache_proxy import get_range_cache_proxy
from core import vlc_instance

def _build_media_actions(pw):
    """Seek/volume callbacks keyed by arrow keycode for HoldRepeatHotkeys."""
    return {
        wx.WXK_UP: lambda: pw.adjust_volume(int(getattr(pw, "volume_step", 5))),
        wx.WXK_DOWN: lambda: pw.adjust_volume(-int(getattr(pw, "volume_step", 5))),
        wx.WXK_LEFT: lambda: pw.seek_relative_ms(-int(getattr(pw, "seek_back_ms", 10000))),
        wx.WXK_RIGHT: lambda: pw.seek_relative_ms(int(getattr(pw, "seek_forward_ms", 10000))),
    }


class _ListItemErrorLogFilter(wx.Log):
    """Drop only the benign "list control item" wxLogError; forward everything else.

    wx.ListCtrl.GetItem/GetItemText/SetItem on an out-of-range row do not raise a
    Python exception — they call wxLogError("Couldn't retrieve information about
    list control item N."), which the default wx log target flushes as a modal
    "BlindRSS Error" dialog. try/except around the call cannot suppress it. Those
    reads are always momentary and harmless here (e.g. a timer callback touching a
    row while the article list is mid-rebuild after expanding/selecting a category),
    so this filter swallows that one message and passes all other wx log records
    through to the previously active target unchanged.
    """

    _NEEDLE = "information about list control item"

    def __init__(self, previous):
        super().__init__()
        self._previous = previous

    def DoLogRecord(self, level, msg, info):
        try:
            if self._NEEDLE in (msg or ""):
                return
        except Exception:
            pass
        prev = self._previous
        if prev is not None:
            try:
                prev.LogRecord(level, msg, info)
            except Exception:
                pass


def _install_wx_log_filter():
    """Route wx logging through _ListItemErrorLogFilter (see its docstring)."""
    try:
        previous = wx.Log.GetActiveTarget()
        if previous is None:
            # No default target yet: installing a forwarder with nowhere to
            # forward would swallow every wx error. Leave wx's default in place.
            return
        wx.Log.SetActiveTarget(_ListItemErrorLogFilter(previous))
    except Exception as e:
        log.debug(f"Could not install wx log filter: {e}")


class GlobalMediaKeys:
    """Media shortcuts for every window that leaves them unused, dialogs included."""

    def __init__(self, frame: MainFrame):
        self.frame = frame

    def handle(self, event) -> bool:
        """Act on a media key. False means that this event is not one."""
        try:
            # They all have Ctrl or Alt. Arrow keys and typing end here.
            if not event.HasModifiers():
                return False

            # Check if the frame is still alive (C++ object valid)
            if not self.frame:
                return False

            key = int(event.GetKeyCode())

            # Ctrl+P: play/pause via the shortcut registry (player.play_pause).
            # This used to hard-toggle the player window, which shadowed the
            # registry's Ctrl+P play/pause binding — pressing Ctrl+P during
            # playback showed/hid the player instead of pausing. Delegating to
            # dispatch_shortcut lets the user's binding win, applies the
            # text-input guard (so it never hijacks Ctrl+P while typing), and
            # keeps it working while a dialog is focused. Show/hide the player
            # is Ctrl+Shift+P (player.show_hide).
            if (
                event.ControlDown()
                and not event.ShiftDown()
                and not event.AltDown()
                and not event.MetaDown()
                and key in (ord('P'), ord('p'))
            ):
                try:
                    focus = wx.Window.FindFocus()
                    if self.frame.dispatch_shortcut(event, focus=focus, apply_text_guard=True):
                        return True
                except Exception as e:
                    log.debug(f"Error dispatching Ctrl+P play/pause: {e}")
                return False

            # Seek/volume arrows: Ctrl+Arrow everywhere, plus Alt(Option)+Arrow
            # on macOS where Ctrl+Left/Right are taken by Mission Control.
            action_name = _hotkeys.resolve_media_action(
                sys.platform,
                ctrl=event.ControlDown(),
                alt=event.AltDown(),
                shift=event.ShiftDown(),
                meta=event.MetaDown(),
                keycode=key,
            )
            if action_name is not None:
                pw = getattr(self.frame, "player_window", None)
                if pw:
                    # Mirror the Ctrl+Arrow gating: only act while audio is playing,
                    # so Alt+Arrow stays free for list/reader navigation otherwise.
                    hk = getattr(self.frame, "_media_hotkeys", None)
                    if hk is not None:
                        playing = False
                        try:
                            playing = bool(getattr(pw, "is_audio_playing", lambda: False)())
                        except Exception:
                            playing = False
                        if playing:
                            actions = _build_media_actions(pw)
                            if hk.handle_ctrl_key(event, actions):
                                return True
        except Exception as e:
            # Suppress dead object errors during shutdown
            if "PyDeadObjectError" not in str(e):
                log.debug(f"Error in GlobalMediaKeys: {e}")
        return False

class RSSApp(wx.App):
    def OnInit(self):
        self.config_manager = ConfigManager()
        # Install UI translations before any UI message is shown, including the
        # single-instance check below (issues #44, #61). "auto" follows the OS
        # locale; English is the fallback.
        try:
            from core import i18n
            i18n.setup(self.config_manager.get("language", "auto"))
        except Exception:
            log.debug("Failed to initialize translations", exc_info=True)

        _install_wx_log_filter()

        self.instance_checker = wx.SingleInstanceChecker("BlindRSS-Instance-Lock")
        if "--blindrss-after-restore" in sys.argv[1:]:
            # Launched by Restore Data while the old copy shuts down.
            import time

            deadline = time.monotonic() + 60
            while self.instance_checker.IsAnotherRunning() and time.monotonic() < deadline:
                time.sleep(0.25)
        if self.instance_checker.IsAnotherRunning():
            # A relaunch (desktop shortcut hotkey, Start menu) means "show me
            # BlindRSS": bring the running window forward instead of erroring.
            from core import single_instance

            if single_instance.activate_existing():
                return False
            wx.MessageBox(_("BlindRSS is already running."), "BlindRSS", wx.ICON_ERROR)
            return False

        # A staged Restore Data lands here: only one copy is running and the
        # database is not open yet.
        try:
            from core import backup
            from core.config import get_data_dir

            if backup.apply_pending_restore(get_data_dir()):
                self.config_manager = ConfigManager()
                try:
                    from core import i18n
                    i18n.setup(self.config_manager.get("language", "auto"))
                except Exception:
                    log.debug("Failed to reinitialize translations", exc_info=True)
        except Exception:
            log.exception("Applying the staged restore failed")

        try:
            set_user_tool_paths({
                "ffmpeg": self.config_manager.get("custom_ffmpeg_path", ""),
                "ffprobe": self.config_manager.get("custom_ffprobe_path", ""),
                "yt-dlp": self.config_manager.get("custom_ytdlp_path", ""),
            })
        except Exception:
            pass
        try:
            from core import captcha_solver

            captcha_solver.configure_from_config(self.config_manager.get)
        except Exception:
            pass
        _enable_debug_console(self.config_manager)
        self.log_path = _configure_file_logging(self.config_manager)
        if sys.platform.startswith("win"):
            try:
                ok, msg = windows_integration.ensure_notification_prerequisites(
                    ensure_start_menu_shortcut=True
                )
                if not ok:
                    log.warning("Windows notification prerequisites are incomplete: %s", msg)
            except Exception:
                log.exception("Failed to enforce Windows notification prerequisites")
        try:
            app_updater.cleanup_update_artifacts()
        except Exception as e:
            log.debug(f"Update cleanup failed: {e}")

        self.provider = get_provider(self.config_manager)
        
        self.frame = MainFrame(self.provider, self.config_manager)
        self.frame.Show(not bool(self.config_manager.get("start_in_system_tray", False)))
        from core import single_instance

        self._activation_server = single_instance.serve(
            lambda: wx.CallAfter(self._activate_from_relaunch)
        )

        # Warm the shared libVLC instance on a background thread shortly after
        # startup so the first playback doesn't wait on the plugin scan.
        utils.start_later(1.2, vlc_instance.warm_async, self.config_manager)

        # Run dependency check after the UI is visible to reduce startup work.
        utils.start_later(2.0, check_and_install_dependencies)

        # Watch the Downloads folder for a freshly exported YouTube cookies.txt
        # and auto-import it (Chromium App-Bound Encryption blocks reading those
        # cookies directly, so the user exports once and we pick it up hands-free).
        self._cookie_watcher = None
        try:
            from core.cookies_import import CookieImportWatcher
            from core.config import get_data_dir

            self._cookie_watcher = CookieImportWatcher(
                self.config_manager,
                get_data_dir(),
                on_import=self._on_cookies_auto_imported,
                on_site_import=self._on_site_cookies_auto_imported,
                on_browser_import=self._on_browser_cookies_auto_imported,
            )
            self._cookie_watcher.start()
        except Exception as e:
            log.debug(f"Cookie import watcher not started: {e}")

        self._bind_global_keys()
        return True

    def _bind_global_keys(self):
        """Make the media shortcuts and F1 work in every window, modal dialogs too.

        wx offers the app each key that no window has used.

        Do not use a wx.EventFilter for this. wx passes it every event of every
        window, and a filter written in Python needs the GIL each time. One arrow
        key in the feed tree makes about 120 events with NVDA running, so speech
        had to wait for more than 100 turns behind the feed workers.
        """
        self._media_keys = GlobalMediaKeys(self.frame)
        self._help_keys = help_context.HelpKeys(self.frame)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_unused_key)
        # No EVT_KEY_DOWN, although wx sends nothing else while a drop-down list is
        # open: that is one more turn for each key in every window.
        # An open menu delivers no key events, only Windows' own WM_HELP.
        self.Bind(wx.EVT_HELP, self._help_keys.on_help)

    def _on_unused_key(self, event):
        if not (self._help_keys.handle(event) or self._media_keys.handle(event)):
            event.Skip()

    def _activate_from_relaunch(self):
        frame = getattr(self, "frame", None)
        if not frame:
            return
        frame.show_and_focus_main(flash=False)
        if sys.platform.startswith("win"):
            # Raise() alone may only flash the taskbar button; the relaunched
            # copy granted this process the foreground with AllowSetForegroundWindow.
            try:
                import ctypes

                ctypes.windll.user32.SetForegroundWindow(frame.GetHandle())
            except Exception:
                pass

    def _on_cookies_auto_imported(self, dest_path):
        """Notify the user (on the UI thread) when cookies were auto-imported."""
        def _notify():
            try:
                frame = getattr(self, "frame", None)
                msg = _("Imported YouTube login cookies from your browser export. They will be used for restricted videos.")
                if frame is not None and hasattr(frame, "_show_windows_notification"):
                    frame._show_windows_notification(_("BlindRSS cookies updated"), msg)
                else:
                    log.info(msg)
            except Exception as e:
                log.debug(f"Cookie auto-import notification failed: {e}")

        try:
            wx.CallAfter(_notify)
        except Exception:
            log.info("Auto-imported YouTube cookies to %s", dest_path)

    def _on_site_cookies_auto_imported(self, src_path):
        """Notify when a fresh Downloads cookies.txt was merged into the site jar."""
        def _notify():
            try:
                frame = getattr(self, "frame", None)
                name = os.path.basename(str(src_path or ""))
                msg = _(
                    "Imported website cookies from {name}. "
                    "Sites behind a browser verification page should now load."
                ).format(name=name)
                if frame is not None and hasattr(frame, "_show_windows_notification"):
                    frame._show_windows_notification(_("BlindRSS cookies updated"), msg)
                else:
                    log.info(msg)
            except Exception as e:
                log.debug(f"Site cookie auto-import notification failed: {e}")

        try:
            wx.CallAfter(_notify)
        except Exception:
            log.info("Auto-imported site cookies from %s", src_path)

    def _on_browser_cookies_auto_imported(self, stats):
        """Notify when session cookies were harvested from installed browsers."""
        def _notify():
            try:
                frame = getattr(self, "frame", None)
                count = int((stats or {}).get("new", 0) or 0)
                youtube = int((stats or {}).get("youtube", 0) or 0)
                msg = ngettext(
                    "Read {count} new cookie from your installed browsers.",
                    "Read {count} new cookies from your installed browsers.",
                    count,
                ).format(count=count)
                if youtube:
                    msg += " " + _("YouTube login is now available.")
                if frame is not None and hasattr(frame, "_show_windows_notification"):
                    frame._show_windows_notification(_("BlindRSS cookies updated"), msg)
                else:
                    log.info(msg)
            except Exception as e:
                log.debug(f"Browser cookie auto-import notification failed: {e}")

        try:
            wx.CallAfter(_notify)
        except Exception:
            log.info("Auto-imported browser cookies: %s", stats)

    def OnExit(self):
        log.info("Shutting down proxies...")
        try:
            server = getattr(self, "_activation_server", None)
            if server is not None:
                server.close()
        except Exception:
            pass
        try:
            watcher = getattr(self, "_cookie_watcher", None)
            if watcher is not None:
                watcher.stop()
        except Exception as e:
            log.debug(f"Error stopping cookie watcher: {e}")
        try:
            get_proxy().stop()
        except Exception as e:
            log.error(f"Error stopping StreamProxy: {e}")
        
        try:
            get_range_cache_proxy().stop()
        except Exception as e:
            log.error(f"Error stopping RangeCacheProxy: {e}")

        try:
            vlc_instance.release_shared()
        except Exception as e:
            log.error(f"Error releasing shared VLC instance: {e}")

        # The gated-page fallback keeps a headless Chromium warm between fetches;
        # without this it would outlive the app as an orphan process.
        try:
            from core import browser_feed
            browser_feed.shutdown()
        except Exception as e:
            log.error(f"Error closing the automated browser session: {e}")
            
        # Release the lock implicitly by object destruction, but explicit delete is good practice
        try:
            del self.instance_checker
        except Exception:
            pass
        return 0

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # How long a feed worker that is busy in Python can make the UI thread wait
    # for the GIL. With the default, 5 ms, keys and speech lag during a refresh.
    sys.setswitchinterval(0.001)
    if sys.platform.startswith("win"):
        # Windows rounds that wait up to its timer tick, 15.6 ms. libVLC sets the
        # tick to 1 ms as well, but only once it has loaded, and by then the
        # start-up refresh is in full swing.
        import ctypes

        ctypes.windll.winmm.timeBeginPeriod(1)
    app = RSSApp()
    app.MainLoop()

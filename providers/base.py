# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import abc
import logging
import threading
import time
from typing import List, Dict, Any, Optional, Tuple
from core import utils
from core.models import Article, Feed

log = logging.getLogger(__name__)

class RSSProvider(abc.ABC):
    """Abstract base class for RSS providers (Local, Feedly, etc.)"""

    # Only providers that report every changed feed may suppress the final
    # metadata reload on a successful refresh with no changed progress states.
    refresh_reports_feed_changes = False

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        # Outcome of the most recent import_opml call, for the completion
        # message and the RSS Log. Keys: imported/failed/skipped counts,
        # bulk (bool), feeds (outlines seen). None until the first import.
        self.last_import_result: Optional[Dict[str, Any]] = None
        self._active_refresh_cancel: Optional[threading.Event] = None
        self._active_refresh_cancel_lock = threading.Lock()

    @abc.abstractmethod
    def get_name(self) -> str:
        pass

    @abc.abstractmethod
    def refresh(self, progress_cb=None, force: bool = False, scheduled: bool = False) -> bool:
        """
        Triggers a sync/refresh of feeds.
        progress_cb: optional callable accepting a feed-state dict per completed feed.
        force: if True, providers should ignore cache headers (ETag/Last-Modified) and force fetch.
        scheduled: True when invoked by the periodic refresh loop. Providers with
            per-feed refresh intervals (the local provider) then skip feeds that
            are not yet due; hosted providers may use bounded recovery/polling.
        """
        pass

    def _begin_refresh_cancel_scope(self) -> threading.Event:
        cancel_event = threading.Event()
        with self._active_refresh_cancel_lock:
            self._active_refresh_cancel = cancel_event
        return cancel_event

    def _end_refresh_cancel_scope(self, cancel_event: threading.Event) -> None:
        with self._active_refresh_cancel_lock:
            if self._active_refresh_cancel is cancel_event:
                self._active_refresh_cancel = None

    def _current_refresh_cancel_event(self) -> Optional[threading.Event]:
        with self._active_refresh_cancel_lock:
            return self._active_refresh_cancel

    def _refresh_cancelled(self, cancel_event: Optional[threading.Event] = None) -> bool:
        event = cancel_event if cancel_event is not None else self._current_refresh_cancel_event()
        return bool(event is not None and event.is_set())

    def _sleep_or_cancel_refresh(self, seconds: float, cancel_event: Optional[threading.Event] = None) -> bool:
        event = cancel_event if cancel_event is not None else self._current_refresh_cancel_event()
        try:
            delay = max(0.0, float(seconds or 0.0))
        except Exception:
            delay = 0.0
        if event is None:
            time.sleep(delay)
            return False
        return bool(event.wait(delay))

    def cancel_refresh(self) -> bool:
        """Request cancellation of the refresh currently in flight.

        Returns True if a running refresh was told to stop, False when there is
        nothing to cancel (or the provider's refresh is a quick server-side
        trigger that cannot be cancelled). Cancellation is cooperative: feeds
        already being fetched finish, the rest are skipped.
        """
        event = self._current_refresh_cancel_event()
        if event is None:
            return False
        event.set()
        return True

    def scheduled_refresh_tick(self, global_interval_s: int) -> int:
        """Seconds the periodic refresh loop should sleep between scheduled refreshes.

        Defaults to the global refresh_interval. Providers with per-feed refresh
        intervals override this so the loop wakes often enough to service the
        fastest feed. 0 or less disables scheduled refreshes.
        """
        try:
            return int(global_interval_s)
        except (TypeError, ValueError):
            return 300

    def should_force_startup_refresh(self) -> bool:
        """Whether the first refresh after launch should bypass conditional caching.

        Conditional GET (ETag/If-Modified-Since) saves bandwidth but many feed
        servers return a spurious 304, so freshly opening the app can leave some
        feeds stale until a manual force-refresh. Providers where forcing is cheap
        (e.g. the local provider, one request per feed) override this to True so the
        startup refresh always pulls current content. Hosted providers that would
        fan out into per-feed requests (e.g. Miniflux) should leave this False.
        """
        return False

    def refresh_feed(self, feed_id: str, progress_cb=None) -> bool:
        """
        Triggers a sync/refresh of a single feed.
        """
        return False

    def refresh_feeds_by_ids(self, feed_ids, progress_cb=None, force: bool = True) -> bool:
        """
        Triggers a sync/refresh for a specific set of feeds.

        Providers with a native/batched endpoint should override this. The default
        uses refresh_feed so targeted UI actions work consistently where possible.
        """
        existing_cancel_event = self._current_refresh_cancel_event()
        cancel_event = existing_cancel_event or self._begin_refresh_cancel_scope()
        ok = True
        try:
            seen = set()
            for raw_id in list(feed_ids or []):
                if self._refresh_cancelled(cancel_event):
                    log.info("%s targeted refresh stopped by user", self.__class__.__name__)
                    break
                feed_id = str(raw_id or "").strip()
                if not feed_id or feed_id in seen:
                    continue
                seen.add(feed_id)
                if not self.refresh_feed(feed_id, progress_cb=progress_cb):
                    ok = False
            return ok
        finally:
            if existing_cancel_event is None:
                self._end_refresh_cancel_scope(cancel_event)

    def _emit_progress(self, progress_cb, state) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(state)
        except Exception:
            pass

    @abc.abstractmethod
    def get_feeds(self) -> List[Feed]:
        pass

    @abc.abstractmethod
    def get_articles(self, feed_id: str) -> List[Article]:
        pass

    # Favorites are optional and currently implemented for the Local provider.
    def supports_favorites(self) -> bool:
        return False

    def toggle_favorite(self, article_id: str):
        """Toggle an article's favorite state.

        Returns:
            bool: new favorite state
            None: unsupported or article not found
        """
        return None

    def set_favorite(self, article_id: str, is_favorite: bool) -> bool:
        """Set favorite state for an article (optional)."""
        return False

    def get_articles_page(self, feed_id: str, offset: int = 0, limit: int = 200) -> Tuple[List[Article], int]:
        """Optional pagination helper.

        Providers that can do server-side paging should override this for speed.
        Default implementation calls get_articles() and slices the result.
        """
        articles = self.get_articles(feed_id) or []
        total = len(articles)
        if offset < 0:
            offset = 0
        if limit is None or int(limit) <= 0:
            return [], total
        limit = int(limit)
        return articles[offset:offset + limit], total

    # Optional: providers can override for fast single-article lookup.
    def get_article_by_id(self, article_id: str) -> Optional[Article]:
        return None

    def get_feed_errors(self) -> List[Dict[str, Any]]:
        """Return feeds whose most recent update attempt failed (issue #32).

        Each entry is a dict with at least: id, title, url, category,
        last_error, last_error_at (epoch seconds or None), last_success_at, and
        consecutive_failures. Providers without per-feed client-side error
        tracking (e.g. hosted services that sync server-side) return [].
        """
        return []

    @abc.abstractmethod
    def mark_read(self, article_id: str) -> bool:
        pass

    @abc.abstractmethod
    def mark_unread(self, article_id: str) -> bool:
        pass

    def mark_read_batch(self, article_ids: List[str]) -> bool:
        """Default implementation: loop over single mark_read."""
        success = True
        for aid in article_ids:
            if not self.mark_read(aid):
                success = False
        return success

    # Optional: providers can override to mark all items in a view (feed/category/all).
    def mark_all_read(self, feed_id: str) -> bool:
        return False
    
    @abc.abstractmethod
    def add_feed(self, url: str, category: str = None) -> bool:
        pass
    
    @abc.abstractmethod
    def remove_feed(self, feed_id: str) -> bool:
        pass

    # Optional: providers that allow editing feed metadata can override.
    def supports_feed_edit(self) -> bool:
        return False

    def supports_feed_url_update(self) -> bool:
        return False

    def update_feed(self, feed_id: str, title: str = None, url: str = None, category: str = None) -> bool:
        return False

    # Optional: providers may support resetting a user-customized title back to provider-managed/default.
    def supports_feed_title_reset(self) -> bool:
        return False

    def reset_feed_title(self, feed_id: str) -> bool:
        return False
        
    def import_opml(self, path: str, target_category: str = None) -> bool:
        """Default implementation using utils.parse_opml and add_feed.

        One feed failing (a False return or an exception) no longer stops
        the rest. Per-feed outcomes go to the RSS Log in one batch,
        successes first so failures survive the log's size cap on huge
        imports, and the counts land in ``last_import_result``. The bool
        return keeps its historic meaning: at least one feed imported.
        """
        from core import rss_log

        try:
            parsed = list(utils.parse_opml(path))
        except Exception as exc:
            reason = str(exc) or exc.__class__.__name__
            self.last_import_result = {
                "imported": 0, "failed": 1, "skipped": 0,
                "bulk": False, "feeds": 0, "whole_file_error": True,
            }
            rss_log.record_rss_log_batch([{
                "category": rss_log.CATEGORY_IMPORT, "level": rss_log.LEVEL_ERROR,
                "title": "", "url": "",
                "message": f"Could not read the OPML file: {reason}",
                "msg_key": rss_log.MSG_OPML_READ_ERROR,
                "msg_params": {"reason": reason},
            }])
            return False

        successes = []
        failures = []
        imported = 0
        for title, url, category in parsed:
            cat = target_category if target_category else category
            reason = ""
            try:
                ok = bool(self.add_feed(url, cat))
            except Exception as exc:
                ok = False
                reason = str(exc) or exc.__class__.__name__
            if ok:
                imported += 1
                successes.append({
                    "category": rss_log.CATEGORY_IMPORT, "level": rss_log.LEVEL_INFO,
                    "title": str(title or ""), "url": str(url or ""),
                    "message": "Imported.",
                    "msg_key": rss_log.MSG_IMPORTED, "msg_params": {},
                })
            else:
                failure_entry = {
                    "category": rss_log.CATEGORY_IMPORT, "level": rss_log.LEVEL_ERROR,
                    "title": str(title or ""), "url": str(url or ""),
                    "message": reason or "The provider rejected this feed (no reason reported).",
                }
                if not reason:
                    failure_entry["msg_key"] = rss_log.MSG_PROVIDER_REJECTED
                    failure_entry["msg_params"] = {}
                failures.append(failure_entry)
        failed = len(failures)
        self.last_import_result = {
            "imported": imported, "failed": failed, "skipped": 0,
            "bulk": False, "feeds": len(parsed),
        }
        summary = (
            f"Import complete: {imported} imported, {failed} failed "
            f"out of {len(parsed)} feeds in the OPML file."
        )
        rss_log.record_rss_log_batch(successes + failures + [{
            "category": rss_log.CATEGORY_IMPORT, "level": rss_log.LEVEL_INFO,
            "title": "", "url": "", "message": summary,
            "msg_key": rss_log.MSG_IMPORT_COMPLETE_TOTAL,
            "msg_params": {
                "imported": imported, "failed": failed, "total": len(parsed),
            },
        }])
        return imported > 0
        
    def export_opml(self, path: str) -> bool:
        """Default implementation using get_feeds and utils.write_opml."""
        feeds = self.get_feeds()
        return utils.write_opml(feeds, path)

    @abc.abstractmethod
    def get_categories(self) -> List[str]:
        """Returns a list of category names."""
        pass

    @abc.abstractmethod
    def add_category(self, title: str, parent_title: str = None) -> bool:
        pass

    @abc.abstractmethod
    def rename_category(self, old_title: str, new_title: str) -> bool:
        pass

    @abc.abstractmethod
    def delete_category(self, title: str) -> bool:
        pass

    def supports_subcategories(self) -> bool:
        """True if this provider supports nested categories (folders within
        folders). Flat providers (most hosted services) return False so the UI
        never offers subcategory creation and nesting is never simulated."""
        return False

    def uncategorized_is_real_category(self) -> bool:
        """True when this provider's "Uncategorized" is an ordinary, deletable
        category rather than the synthetic "no category" bucket (issue #86).

        For most providers "Uncategorized" is virtual: the local provider seeds
        it as a protected sentinel, and the Google-Reader-style hosts (Inoreader,
        BazQux, TheOldReader) use it to mean "no folder", which has no server
        object to manage. Miniflux is the exception -- it requires every feed to
        have a category, so "no category" is a real category the user can rename
        or delete like any other. Only there should the system-folder guards on
        rename/remove step aside.
        """
        return False

    def move_category(self, title: str, parent_title: str = None) -> bool:
        """Re-parent a category (issue #86); parent_title=None means top level.

        Only meaningful where categories can nest, so the flat default refuses:
        a provider that is flat upstream has no parent to move a category to,
        and simulating one locally is exactly what supports_subcategories()
        exists to prevent.
        """
        return False

    def get_category_hierarchy(self) -> dict:
        """Return {category_path: parent_path} mapping. Providers that do not
        support nesting are flat, so return an empty mapping (every category is
        top-level) regardless of any stale local rows."""
        if not self.supports_subcategories():
            return {}
        from core.db import get_category_hierarchy
        return get_category_hierarchy()

    # Optional: providers that offer server-side "fetch original content" can override this.
    def fetch_full_content(self, article_id: str, url: str = ""):
        return None

    # Optional: providers can implement chapter fetching for specific articles.
    def get_article_chapters(self, article_id: str) -> List[Dict]:
        return utils.get_chapters_from_db(article_id)

    # Optional: providers can implement article deletion.
    def supports_article_delete(self) -> bool:
        return False

    def delete_article(self, article_id: str) -> bool:
        return False

    # Optional: providers that preserve deleted items (a restorable "Deleted
    # Articles" view) can override these. The local provider snapshots deletions
    # into its tombstone table; hosted providers delete server-side and cannot
    # restore, so they leave this off.
    def supports_restore_deleted(self) -> bool:
        return False

    def restore_article(self, article_id: str, feed_id: str | None = None) -> bool:
        _ = feed_id
        return False

    # Optional: Smart Folders (rule-based virtual folders). Local-only feature;
    # hosted providers keep it off since their articles are not in the local table.
    def supports_smart_folders(self) -> bool:
        return False

    def get_smart_folders(self):
        return []

    def create_smart_folder(self, name, rule):
        return None

    def update_smart_folder(self, folder_id, name=None, rule=None):
        return False

    def delete_smart_folder(self, folder_id):
        return False


class HostedArticleMediaMixin:
    """Media a hosted reader cannot carry: NPR player audio and Detect Audio results.

    Hosted services only relay the feed's enclosures and cannot store new ones, so
    both live in the local ``hosted_article_media`` sidecar, keyed by the provider's
    account-scoped ``_chapter_cache_key``. Call ``_attach_hosted_media`` on every
    freshly built page of articles (from loader threads, never the UI thread).
    """

    def _attach_hosted_media(self, articles) -> None:
        from core import npr

        try:
            timeout_s = float(self.config.get("feed_timeout_seconds", 15) or 15)
            npr.attach_hosted_media(articles, self._chapter_cache_key, timeout_s=timeout_s)
        except Exception:
            log.debug("%s stored/NPR media lookup failed", self.get_name(), exc_info=True)

    def update_article_media(self, article_id: str, media_url: str, media_type: str) -> bool:
        from core import db

        key = self._chapter_cache_key(str(article_id))
        if not key or not media_url:
            return False
        db.set_hosted_article_media(key, media_url, media_type)
        return True

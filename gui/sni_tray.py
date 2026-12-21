# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS.
# SPDX-License-Identifier: MIT
# ruff: noqa: F821 - the quoted "i"/"s"/"as" annotations in the D-Bus
# interface classes are dbus-next signature strings, not Python names.

"""A real StatusNotifierItem tray icon for Linux.

wx's TaskBarIcon on Linux is a GtkStatusIcon: an XEmbed plug in the
notification area. MATE (and other panels) expose that plug to assistive
technology as a nameless icon with no action, so a screen-reader user can
focus it but cannot press Enter on it and cannot open its context menu
from the keyboard; Discord and Telegram work because they register a
StatusNotifierItem, which the panel shows as a named button whose click
action sends Activate. This module registers the same protocol over
D-Bus (org.kde.StatusNotifierItem plus a com.canonical.dbusmenu menu):

- Activate and SecondaryActivate call ``on_activate``.
- Menu items come from ``menu_provider`` each time the host asks, and a
  click on one calls ``on_select`` with the item's key.
- When no watcher or no StatusNotifier host is running, ``start()``
  returns False and the caller falls back to the wx tray icon.

The D-Bus service runs on an asyncio loop in a daemon thread (dbus-next
is a pure-Python package, so frozen Linux builds can carry it); every
user callback is handed back through ``post``, which the caller wires
to wx.CallAfter. Importing this module never requires dbus-next: it is
imported inside ``start()`` so the pure layout helpers can be tested
anywhere.
"""

import threading

# Menu item keys that build_layout turns into integer D-Bus menu ids.
FIRST_ITEM_ID = 1


def assign_item_ids(items, first=FIRST_ITEM_ID):
    """Give every selectable item a stable integer id, in menu order.

    ``items`` is a list of dicts: ``key``/``label`` for a normal item,
    ``type: "separator"`` for a separator (never selectable), and
    ``children`` for a submenu. Returns ``(layout_items, key_by_id)``
    where layout_items mirrors the input with an ``id`` on every item.
    """
    key_by_id = {}
    next_id = [first]

    def walk(entries):
        laid_out = []
        for entry in entries:
            item = dict(entry)
            if item.get("type") == "separator":
                item["id"] = next_id[0]
                next_id[0] += 1
                laid_out.append(item)
                continue
            item["id"] = next_id[0]
            next_id[0] += 1
            key_by_id[item["id"]] = item.get("key")
            if item.get("children"):
                item["children"] = walk(item["children"])
            laid_out.append(item)
        return laid_out

    return walk(list(items or [])), key_by_id


def layout_dicts(items):
    """The plain (id, properties, children) tree for a laid-out menu.

    Properties carry explicit ``enabled`` and ``visible``: some hosts
    render an item without them as a blank row. Separators carry the
    dbusmenu ``type: separator`` property and no label.
    """
    tree = []
    for item in items or []:
        if item.get("type") == "separator":
            tree.append((item["id"], {"type": "separator"}, []))
            continue
        props = {
            "label": item.get("label", ""),
            "enabled": bool(item.get("enabled", True)),
            "visible": bool(item.get("visible", True)),
        }
        children = layout_dicts(item.get("children") or [])
        if children:
            props["children-display"] = "submenu"
        tree.append((item["id"], props, children))
    return tree


def argb_pixmap(width, height, rgb, alpha=None):
    """One IconPixmap entry ``(width, height, ARGB bytes)``.

    The StatusNotifierItem pixmap format is 4 bytes per pixel in
    A, R, G, B order. ``rgb`` is wx.Image-style packed RGB; ``alpha``
    is a matching packed alpha plane, or None for a solid icon.
    """
    width = int(width)
    height = int(height)
    count = width * height
    data = bytearray(count * 4)
    for i in range(count):
        data[i * 4] = alpha[i] if alpha is not None else 255
        data[i * 4 + 1] = rgb[i * 3]
        data[i * 4 + 2] = rgb[i * 3 + 1]
        data[i * 4 + 3] = rgb[i * 3 + 2]
    return (width, height, bytes(data))


class SniTray:
    """Owns the D-Bus connection and thread for one tray icon."""

    def __init__(
        self,
        *,
        app_id,
        title,
        tooltip="",
        icon_name="",
        icon_pixmaps=(),
        menu_provider,
        on_activate,
        on_select,
        post,
    ):
        self.app_id = str(app_id)
        self.title = str(title)
        self.tooltip = str(tooltip or title)
        self.icon_name = str(icon_name or "")
        self.icon_pixmaps = list(icon_pixmaps or [])
        self._menu_provider = menu_provider
        self._on_activate = on_activate
        self._on_select = on_select
        self._post = post
        self._thread = None
        self._loop = None
        self._bus = None
        self._sni = None
        self._menu = None
        self._started = threading.Event()
        self._available = False
        self._revision = 1
        self._key_by_id = {}

    # -- lifecycle ------------------------------------------------------

    def start(self, timeout=3.0):
        """Register with the StatusNotifier watcher; True when hosted.

        Blocks the calling (UI) thread only for the registration
        handshake, so the caller can fall back to the wx icon at once
        when there is no SNI host on this desktop.
        """
        if self._thread is not None:
            return self._available
        try:
            import dbus_next  # noqa: F401
        except Exception:  # noqa: BLE001 - no D-Bus, caller falls back
            return False
        self._thread = threading.Thread(
            target=self._run, name=f"{self.app_id}-sni-tray", daemon=True
        )
        self._thread.start()
        self._started.wait(timeout)
        return self._available

    def is_available(self):
        return bool(self._available and self._thread and self._thread.is_alive())

    def dispose(self):
        loop = self._loop
        self._available = False
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(self._stop_async)

    # -- changes from the UI thread --------------------------------------

    def set_tooltip(self, text):
        text = str(text or "")
        if text == self.tooltip:
            return
        self.tooltip = text
        self._emit("NewToolTip")

    def refresh_menu(self):
        """Tell the host the menu changed (it asks for the layout again)."""
        self._revision += 1
        self._emit("LayoutUpdated", self._revision)

    def _emit(self, signal, *args):
        loop = self._loop
        bus = self._bus
        if loop is None or bus is None or not loop.is_running():
            return
        if signal == "LayoutUpdated":
            path, interface = "/Menu", "com.canonical.dbusmenu"
            signature, body = "ui", [int(args[0]), 0]
        else:
            path, interface = "/StatusNotifierItem", "org.kde.StatusNotifierItem"
            signature, body = "", []

        def send():
            try:
                from dbus_next import Message

                bus.send(
                    Message.new_signal(path, interface, signal, signature, body)
                )
            except Exception:  # noqa: BLE001, S110 - best-effort tray signal
                pass

        loop.call_soon_threadsafe(send)

    # -- D-Bus thread -----------------------------------------------------

    def _stop_async(self):
        bus = self._bus
        if bus is not None:
            try:
                bus.disconnect()
            except Exception:  # noqa: BLE001, S110 - best-effort tray signal
                pass
        self._bus = None

    def _run(self):
        import asyncio

        try:
            asyncio.run(self._serve())
        except Exception:  # noqa: BLE001 - unavailable tray, caller falls back
            self._available = False
        finally:
            self._started.set()

    async def _serve(self):
        import os

        from dbus_next import BusType, Message
        from dbus_next.aio import MessageBus

        tray = self

        # Built here, not at module import: dbus-next is only a Linux
        # dependency, and the interface classes need it at class creation.
        from dbus_next import PropertyAccess, Variant
        from dbus_next.service import ServiceInterface, dbus_property, method

        class Sni(ServiceInterface):
            def __init__(self):
                super().__init__("org.kde.StatusNotifierItem")

            @method()
            def Activate(self, x: "i", y: "i"):
                tray._post(tray._on_activate)

            @method()
            def SecondaryActivate(self, x: "i", y: "i"):
                tray._post(tray._on_activate)

            @method()
            def ContextMenu(self, x: "i", y: "i"):
                # The host shows the exported dbusmenu itself.
                pass

            @method()
            def Scroll(self, delta: "i", orientation: "s"):
                pass

            @dbus_property(access=PropertyAccess.READ)
            def Category(self) -> "s":
                return "ApplicationStatus"

            @dbus_property(access=PropertyAccess.READ)
            def Id(self) -> "s":
                return tray.app_id

            @dbus_property(access=PropertyAccess.READ)
            def Title(self) -> "s":
                return tray.title

            @dbus_property(access=PropertyAccess.READ)
            def Status(self) -> "s":
                return "Active"

            @dbus_property(access=PropertyAccess.READ)
            def WindowId(self) -> "i":
                return 0

            @dbus_property(access=PropertyAccess.READ)
            def IconName(self) -> "s":
                return tray.icon_name

            @dbus_property(access=PropertyAccess.READ)
            def IconPixmap(self) -> "a(iiay)":
                return [[w, h, data] for w, h, data in tray.icon_pixmaps]

            @dbus_property(access=PropertyAccess.READ)
            def ToolTip(self) -> "(sa(iiay)ss)":
                return [
                    tray.icon_name,
                    [[w, h, data] for w, h, data in tray.icon_pixmaps],
                    tray.title,
                    tray.tooltip,
                ]

            @dbus_property(access=PropertyAccess.READ)
            def ItemIsMenu(self) -> "b":
                return False

            @dbus_property(access=PropertyAccess.READ)
            def Menu(self) -> "o":
                return "/Menu"

        class DbusMenu(ServiceInterface):
            def __init__(self):
                super().__init__("com.canonical.dbusmenu")

            def _variant_tree(self, entries):
                out = []
                for item_id, props, children in entries:
                    wrapped = {
                        name: Variant(
                            "b" if isinstance(value, bool) else "s", value
                        )
                        for name, value in props.items()
                    }
                    out.append(
                        Variant(
                            "(ia{sv}av)",
                            [item_id, wrapped, self._variant_tree(children)],
                        )
                    )
                return out

            @method()
            def GetLayout(
                self, parentId: "i", recursionDepth: "i", propertyNames: "as"
            ) -> "u(ia{sv}av)":
                # Two top-level return values (revision, layout); a
                # struct around both makes MATE reject the reply type.
                items, key_by_id = assign_item_ids(tray._menu_provider())
                tray._key_by_id = key_by_id
                if parentId != 0:
                    return [tray._revision, [parentId, {}, []]]
                return [
                    tray._revision,
                    [
                        0,
                        {"children-display": Variant("s", "submenu")},
                        self._variant_tree(layout_dicts(items)),
                    ],
                ]

            @method()
            def GetGroupProperties(
                self, ids: "ai", propertyNames: "as"
            ) -> "a(ia{sv})":
                items, _ = assign_item_ids(tray._menu_provider())
                flat = {}

                def collect(entries):
                    for item_id, props, children in entries:
                        flat[item_id] = props
                        collect(children)

                collect(layout_dicts(items))
                return [
                    [
                        item_id,
                        {
                            name: Variant(
                                "b" if isinstance(value, bool) else "s", value
                            )
                            for name, value in flat[item_id].items()
                        },
                    ]
                    for item_id in ids
                    if item_id in flat
                ]

            @method()
            def Event(self, id: "i", eventId: "s", data: "v", timestamp: "u"):
                if eventId != "clicked":
                    return
                _, key_by_id = assign_item_ids(tray._menu_provider())
                key = key_by_id.get(id, tray._key_by_id.get(id))
                if key is not None:
                    tray._post(lambda key=key: tray._on_select(key))

            @method()
            def AboutToShow(self, id: "i") -> "b":
                return False

            @dbus_property(access=PropertyAccess.READ)
            def Version(self) -> "u":
                return 3

            @dbus_property(access=PropertyAccess.READ)
            def TextDirection(self) -> "s":
                return "ltr"

            @dbus_property(access=PropertyAccess.READ)
            def Status(self) -> "s":
                return "normal"

            @dbus_property(access=PropertyAccess.READ)
            def IconThemePath(self) -> "as":
                return []

        bus = await MessageBus(bus_type=BusType.SESSION).connect()
        self._bus = bus
        self._loop = __import__("asyncio").get_running_loop()
        self._sni = Sni()
        self._menu = DbusMenu()
        bus.export("/StatusNotifierItem", self._sni)
        bus.export("/Menu", self._menu)
        name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        reply = await bus.request_name(name)
        from dbus_next import RequestNameReply

        if reply not in (RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER):
            raise RuntimeError(f"tray bus name not owned: {reply}")
        # No host, no icon: report unavailable so the caller falls back.
        owner = await bus.call(
            Message(
                destination="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus",
                member="GetNameOwner",
                signature="s",
                body=["org.kde.StatusNotifierWatcher"],
            )
        )
        if owner.message_type.name == "ERROR":
            raise RuntimeError("no StatusNotifierWatcher")
        hosted = await bus.call(
            Message(
                destination="org.kde.StatusNotifierWatcher",
                path="/StatusNotifierWatcher",
                interface="org.freedesktop.DBus.Properties",
                member="Get",
                signature="ss",
                body=["org.kde.StatusNotifierWatcher", "IsStatusNotifierHostRegistered"],
            )
        )
        if hosted.message_type.name == "ERROR" or not hosted.body[0].value:
            raise RuntimeError("no StatusNotifier host registered")
        registered = await bus.call(
            Message(
                destination="org.kde.StatusNotifierWatcher",
                path="/StatusNotifierWatcher",
                interface="org.kde.StatusNotifierWatcher",
                member="RegisterStatusNotifierItem",
                signature="s",
                body=[name],
            )
        )
        if registered.message_type.name == "ERROR":
            raise RuntimeError("StatusNotifier registration failed")
        self._available = True
        self._started.set()
        await bus.wait_for_disconnect()

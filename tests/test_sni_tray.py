# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS.
# SPDX-License-Identifier: MIT

"""Pure-helper tests for the Linux StatusNotifierItem tray.

The D-Bus service itself needs a session bus and a panel, so it is
exercised live on a Linux desktop; the menu layout and pixmap shaping
that every host consumes are tested here without one.
"""

import unittest

from gui.sni_tray import argb_pixmap, assign_item_ids, layout_dicts


class MenuLayoutTests(unittest.TestCase):
    def test_ids_follow_menu_order_and_skip_nothing(self):
        items, key_by_id = assign_item_ids(
            [
                {"key": "open", "label": "Open BlindRSS"},
                {"type": "separator"},
                {
                    "key": "player",
                    "label": "Player",
                    "children": [{"key": "play", "label": "Play"}],
                },
                {"key": "exit", "label": "Exit"},
            ]
        )
        self.assertEqual([item["id"] for item in items], [1, 2, 3, 5])
        self.assertEqual(items[2]["children"][0]["id"], 4)
        self.assertEqual(key_by_id[1], "open")
        self.assertEqual(key_by_id[4], "play")
        self.assertNotIn(2, key_by_id, "a separator is never selectable")

    def test_layout_carries_explicit_enabled_and_visible(self):
        items, _ = assign_item_ids(
            [{"key": "open", "label": "Open", "enabled": False}]
        )
        [(item_id, props, children)] = layout_dicts(items)
        self.assertEqual(item_id, 1)
        self.assertEqual(props["label"], "Open")
        self.assertIs(props["enabled"], False)
        self.assertIs(props["visible"], True)
        self.assertEqual(children, [])

    def test_submenu_is_marked_for_the_host(self):
        items, _ = assign_item_ids(
            [
                {
                    "key": "player",
                    "label": "Player",
                    "children": [{"key": "play", "label": "Play"}],
                }
            ]
        )
        [(_, props, children)] = layout_dicts(items)
        self.assertEqual(props["children-display"], "submenu")
        self.assertEqual(children[0][1]["label"], "Play")

    def test_separator_has_no_label(self):
        items, _ = assign_item_ids([{"type": "separator"}])
        [(_, props, _)] = layout_dicts(items)
        self.assertEqual(props, {"type": "separator"})


class PixmapTests(unittest.TestCase):
    def test_argb_pixmap_reorders_rgb_and_adds_opaque_alpha(self):
        width, height, data = argb_pixmap(2, 1, bytes([255, 0, 0, 0, 255, 0]))
        self.assertEqual((width, height), (2, 1))
        self.assertEqual(data, bytes([255, 255, 0, 0, 255, 0, 255, 0]))

    def test_argb_pixmap_uses_given_alpha(self):
        _, _, data = argb_pixmap(1, 1, bytes([10, 20, 30]), bytes([99]))
        self.assertEqual(data, bytes([99, 10, 20, 30]))


if __name__ == "__main__":
    unittest.main()

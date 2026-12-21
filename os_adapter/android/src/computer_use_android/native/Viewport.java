// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
package org.openjiuwen.computeruse.android;

import android.graphics.Point;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;

import static org.openjiuwen.computeruse.android.Driver.reject;

/** Resolve a named child or wrapper to one visible lane. An explicit press stays put. */
final class Viewport {
    private final Driver.Screen screen;
    private final boolean vertical;

    Viewport(Driver.Screen screen, boolean vertical) {
        this.screen = screen;
        this.vertical = vertical;
    }

    private boolean scrolls(AccessibilityNodeInfo n) {
        List<AccessibilityAction> actions = n.getActionList();
        boolean y = actions.contains(AccessibilityAction.ACTION_SCROLL_DOWN)
                || actions.contains(AccessibilityAction.ACTION_SCROLL_UP);
        boolean x = actions.contains(AccessibilityAction.ACTION_SCROLL_LEFT)
                || actions.contains(AccessibilityAction.ACTION_SCROLL_RIGHT);
        return (vertical ? y : x) || (!x && !y && n.isScrollable());
    }

    private void lanes(AccessibilityNodeInfo root, List<AccessibilityNodeInfo> result,
                       HashSet<AccessibilityNodeInfo> seen, int depth) {
        if (depth >= 128 || seen.size() >= 4096 || !seen.add(root)) return;
        for (int i = 0; i < root.getChildCount() && result.size() < 2; ++i) {
            AccessibilityNodeInfo n = root.getChild(i);
            if (n == null || !n.isVisibleToUser()) continue;
            if (scrolls(n)) result.add(n);
            else lanes(n, result, seen, depth + 1);
        }
    }

    private Rect areaAt(AccessibilityNodeInfo node, Point point, Rect best,
                        HashSet<AccessibilityNodeInfo> seen, int depth) {
        if (node == null || depth >= 128 || seen.size() >= 4096 || !seen.add(node)) return best;
        Rect rect = Nodes.bounds(node, screen);
        if (!rect.isEmpty() && !rect.contains(point.x, point.y)) return best;
        if (!rect.isEmpty() && node.isVisibleToUser() && scrolls(node)
                && rect.width() * rect.height() < best.width() * best.height()) best = rect;
        for (int i = 0; i < node.getChildCount(); ++i) {
            best = areaAt(node.getChild(i), point, best, seen, depth + 1);
        }
        return best;
    }

    private Rect area(AccessibilityNodeInfo node, Point press) {
        if (node == null) {
            Rect display = new Rect(0, 0, screen.size.x, screen.size.y);
            return areaAt(screen.root, press, display, new HashSet<>(), 0);
        }
        Rect rect = Nodes.bounds(node, screen);
        if (scrolls(node)) return rect;
        ArrayList<AccessibilityNodeInfo> children = new ArrayList<>();
        lanes(node, children, new HashSet<>(), 0);
        if (children.size() == 1) {
            Rect child = Nodes.bounds(children.get(0), screen);
            if (child.intersect(rect)) return child;
        }
        if (!children.isEmpty()) return rect;
        AccessibilityNodeInfo parent = node.getParent();
        for (int i = 0; parent != null && i < 128; ++i, parent = parent.getParent()) {
            if (scrolls(parent)) return Nodes.bounds(parent, screen);
        }
        return rect;
    }

    Point[] scroll(AccessibilityNodeInfo node, Point press, int direction, double pages) {
        Rect rect = area(node, press);
        if (rect.isEmpty()) throw reject("No visible scrollable region");
        int length = vertical ? rect.height() : rect.width();
        int margin = Math.min(Math.max(1, Math.round(length * .06f)), Math.max(0, (length - 2) / 2));
        int low = (vertical ? rect.top : rect.left) + margin;
        int high = (vertical ? rect.bottom : rect.right) - Math.max(1, margin);
        int delta = -direction * Math.max(1, (int) Math.round(length * Math.min(1.0, pages)));
        int start = vertical ? press.y : press.x;
        if (node != null) {
            delta = Math.min(high - low, Math.max(low - high, delta));
            start = Math.round((low + high - delta) / 2f);
            if (!rect.contains(press.x, press.y)) press.set(rect.centerX(), rect.centerY());
            if (vertical) press.y = start; else press.x = start;
        } else {
            high = Math.max(start, high);
            low = Math.min(start, low);
        }
        int end = Math.max(low, Math.min(high, start + delta));
        if (start == end) throw reject("No space for a scroll from this point");
        return new Point[] {press, vertical ? new Point(press.x, end) : new Point(end, press.y)};
    }
}

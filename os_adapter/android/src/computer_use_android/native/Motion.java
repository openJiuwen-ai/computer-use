// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
package org.openjiuwen.computeruse.android;

import android.graphics.Point;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayList;
import java.util.HashSet;

/** A motion belongs to the foreground that received it. Observe the contact
 * lanes locally, without waiting for all accessibility traffic to stop. */
final class Motion {
    private final String window, name;
    private final ArrayList<Rect> areas = new ArrayList<>();
    private String keyboard;
    private final long expires = SystemClock.uptimeMillis() + 1800;

    Motion(Driver.Screen screen, ArrayList<Point> contacts) {
        window = screen.window;
        name = screen.name;
        int radius = Math.max(1, Math.min(screen.size.x, screen.size.y) / 8);
        for (Point p : contacts) areas.add(new Rect(p.x-radius, p.y-radius, p.x+radius, p.y+radius));
    }

    static Motion editor(Driver.Screen screen, String before) {
        Motion watch = new Motion(screen, new ArrayList<>());
        watch.keyboard = before;
        return watch;
    }

    boolean pending() { return SystemClock.uptimeMillis() < expires; }

    private void collect(AccessibilityNodeInfo node, HashSet<AccessibilityNodeInfo> seen,
                         ArrayList<Object> state, int depth) {
        if (node == null || depth >= 128 || seen.size() >= 4096 || !seen.add(node)) return;
        Rect bounds = new Rect();
        node.getBoundsInScreen(bounds);
        boolean nearby = false;
        for (Rect area : areas) nearby |= Rect.intersects(bounds, area);
        if (!nearby && !bounds.isEmpty()) return;
        if (nearby && node.isVisibleToUser()) {
            state.add(bounds);
            if (node.getChildCount() == 0 || node.isScrollable()) state.add(Nodes.text(node));
            state.add(node.isSelected());
        }
        for (int i = 0; i < node.getChildCount(); ++i) {
            collect(node.getChild(i), seen, state, depth + 1);
        }
    }

    boolean settle(Driver driver) {
        ArrayList<Object> previous = null;
        long since = 0;
        while (pending()) {
            long now = SystemClock.uptimeMillis();
            Driver.Screen current = driver.current();
            if (!current.window.equals(window) || !current.name.equals(name)) return true;
            ArrayList<Object> state = new ArrayList<>();
            if (keyboard != null) {
                String currentKeyboard = driver.geometry(current);
                // A visible editor may gain focus well before the IME window
                // appears. Wait only on a request likely to open/close it.
                if (keyboard.equals(currentKeyboard) && now < expires - 1250) {
                    SystemClock.sleep(35);
                    continue;
                }
                state.add(currentKeyboard);
                if (current.root != null) state.add(Nodes.bounds(current.root, current));
            } else {
                collect(current.root, new HashSet<>(), state, 0);
            }
            if (!state.equals(previous)) {
                previous = state;
                since = now;
            } else if (now - since >= 120) {
                return true;
            }
            SystemClock.sleep(Math.max(1, now + 45 - SystemClock.uptimeMillis()));
        }
        return false;
    }
}

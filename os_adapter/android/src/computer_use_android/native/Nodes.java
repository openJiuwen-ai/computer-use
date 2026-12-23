// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
package org.openjiuwen.computeruse.android;

import android.graphics.Rect;
import android.os.Build;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

import static org.openjiuwen.computeruse.android.Driver.stale;

/** Keep Android source node identity. Text, selection and geometry are mutable observations. */
final class Nodes {
    private static final int LIMIT = 4096;
    private long next;
    private final LinkedHashMap<String, Entry> byId = new LinkedHashMap<>(128, 0.75f, true);
    private final Map<AccessibilityNodeInfo, String> identities = new HashMap<>();

    static String string(CharSequence value) {
        return value == null ? "" : value.toString();
    }

    static String text(AccessibilityNodeInfo node) {
        if (node.isPassword()) return "";
        String text = string(node.getText());
        return text.isEmpty() ? string(node.getContentDescription()) : text;
    }

    private static String unique(AccessibilityNodeInfo node) {
        return Build.VERSION.SDK_INT >= 33 ? string(node.getUniqueId()) : "";
    }

    private static boolean changed(String before, String after) {
        return !before.isEmpty() && !after.isEmpty() && !before.equals(after);
    }

    // CollectionItemInfo belongs to the holder. A reused child button may
    // retain precisely the same source, view ID, type and label.
    private static final class Record {
        final AccessibilityNodeInfo holder;
        final String id;
        final int row, column;

        Record(AccessibilityNodeInfo holder) {
            this.holder = holder;
            id = unique(holder);
            AccessibilityNodeInfo.CollectionItemInfo item = holder.getCollectionItemInfo();
            row = item.getRowIndex();
            column = item.getColumnIndex();
        }

        boolean matches(Record current) {
            if (current == null) return true;
            if (!id.isEmpty() && !current.id.isEmpty()) return id.equals(current.id);
            return (row < 0 || current.row < 0 || row == current.row)
                    && (column < 0 || current.column < 0 || column == current.column);
        }

        boolean current(AccessibilityNodeInfo child) {
            // A scoped read can start below the row. Verify the nearest
            // record even when no intervening list snapshot was requested.
            AccessibilityNodeInfo n = child;
            for (int depth = 0; n != null && depth < 128; depth++, n = n.getParent()) {
                if (!n.equals(child) && n.equals(holder)) n.refresh();
                if (n.getCollectionItemInfo() != null) return matches(new Record(n));
            }
            return true;
        }
    }

    private static final class Entry {
        final AccessibilityNodeInfo ref;
        final String view, type, unique;
        final Record record;

        Entry(AccessibilityNodeInfo n, Record record) {
            ref = n;
            view = string(n.getViewIdResourceName());
            type = string(n.getClassName());
            unique = unique(n);
            this.record = record;
        }

        boolean matches(AccessibilityNodeInfo n) {
            return ref.equals(n)
                    && !changed(type, string(n.getClassName()))
                    && !changed(view, string(n.getViewIdResourceName()))
                    && !changed(unique, unique(n));
        }
    }

    private String remember(AccessibilityNodeInfo node, Record record) {
        String old = identities.get(node);
        if (old != null) {
            Entry entry = byId.get(old);
            if (entry.matches(node) && (entry.record == null || entry.record.matches(record))) {
                if (entry.record == null && record != null) byId.put(old, new Entry(node, record));
                return old;
            }
            byId.remove(old);
        }
        String id = Long.toString(++next);
        identities.put(node, id);
        byId.put(id, new Entry(node, record));
        if (byId.size() > LIMIT) {
            Entry evicted = byId.remove(byId.keySet().iterator().next());
            identities.remove(evicted.ref);
        }
        return id;
    }

    AccessibilityNodeInfo resolve(String id, Driver.Screen screen) {
        return resolve(id, screen, 0);
    }

    AccessibilityNodeInfo resolve(String id, Driver.Screen screen, long focusDeadline) {
        Entry entry = byId.get(id);
        if (entry == null) throw stale("Android element reference expired");
        AccessibilityNodeInfo n = entry.ref;
        if (screen.root == null || n.getWindowId() != screen.root.getWindowId()) {
            throw stale("The Android window owning this element has changed");
        }
        // A WebView can temporarily mark a focused field as invisible while scrolling
        // it above the IME. Keep the source node, window and record. Never refind by text.
        long until = focusDeadline;
        if (until == 0 && n.isEditable() && n.isFocused()) until = SystemClock.uptimeMillis() + 550;
        do {
            if (!n.refresh() || !entry.matches(n)) break;
            if (entry.record != null && !entry.record.current(n)) {
                throw stale("The list row was reused for a different item");
            }
            if (n.isVisibleToUser()) return n;
            if (!n.isEditable() || SystemClock.uptimeMillis() >= until) break;
            SystemClock.sleep(30);
        } while (true);
        throw stale("The original Android element is no longer visible");
    }

    static Rect bounds(AccessibilityNodeInfo node, Driver.Screen screen) {
        Rect rect = new Rect();
        node.getBoundsInScreen(rect);
        if (!rect.intersect(0, 0, screen.size.x, screen.size.y)) rect.setEmpty();
        return rect;
    }

    private static String role(AccessibilityNodeInfo node) {
        String type = string(node.getClassName());
        if (node.isEditable() || type.endsWith("EditText")) return "textField";
        if (type.endsWith("RadioButton")) return "radioButton";
        if (type.endsWith("Switch") || type.endsWith("ToggleButton")) return "switch";
        if (node.isCheckable()) return "checkBox";
        if (type.endsWith("Button")) return "button";
        if (type.endsWith("SeekBar")) return "slider";
        if (type.endsWith("ProgressBar")) return "progressIndicator";
        if (type.endsWith("Spinner")) return "comboBox";
        if (type.endsWith("ImageView")) return node.isClickable() ? "button" : "image";
        if (node.getCollectionInfo() != null) return "list";
        if (node.getCollectionItemInfo() != null) return "listItem";
        if (node.isScrollable()) return "scrollArea";
        if (node.isClickable()) return "button";
        if (node.getText() != null || type.endsWith("TextView")) return "staticText";
        return node.getChildCount() > 0 ? "group" : "other";
    }

    void snapshot(AccessibilityNodeInfo root, Driver.Screen screen, JSONObject result) throws Exception {
        JSONArray items = new JSONArray();
        Set<AccessibilityNodeInfo> seen = new HashSet<>();
        if (root != null) visit(root, null, screen, seen, items, 0, null, null);
        result.put("nodes", items);
        // Activity launch can finish before Chromium has published any document content.
        boolean meaningful = false;
        for (int i = 0; i < items.length() && !meaningful; ++i) {
            JSONObject item = items.getJSONObject(i);
            meaningful = !item.optString("text").isEmpty() || !item.optString("label").isEmpty()
                    || !item.optString("hint").isEmpty() || "textField".equals(item.getString("role"));
        }
        if (!meaningful) result.put("placeholder", true);
        if (seen.size() >= LIMIT) result.put("truncated", true);
    }

    private void visit(AccessibilityNodeInfo node, String parent, Driver.Screen screen,
                       Set<AccessibilityNodeInfo> seen, JSONArray items, int depth, Rect viewport,
                       Record record) throws Exception {
        if (depth >= 128 || seen.size() >= LIMIT || !seen.add(node)) return;
        Rect rect = bounds(node, screen);
        // Chromium may clamp off-screen descendants exactly to the WebView edge.
        // They do not have a visible area, even when the display extends below the view.
        if (viewport != null && !rect.intersect(viewport)) rect.setEmpty();
        if ("android.webkit.WebView".contentEquals(string(node.getClassName())) && !rect.isEmpty()) {
            viewport = rect;
        }
        if (node.getCollectionItemInfo() != null) record = new Record(node);
        if (node.isVisibleToUser() && !rect.isEmpty()) {
            String id = remember(node, record);
            JSONObject item = new JSONObject().put("id", id).put("parent", parent)
                    .put("role", role(node)).put("enabled", node.isEnabled())
                    .put("rect", new JSONArray().put(rect.left).put(rect.top).put(rect.width()).put(rect.height()));
            if (!node.isPassword()) item.put("text", node.getText());
            item.put("label", node.getContentDescription());
            item.put("hint", node.getHintText());
            if (Build.VERSION.SDK_INT >= 30) item.put("state", node.getStateDescription());
            item.put("identifier", node.getViewIdResourceName());
            if (node.isClickable()) item.put("clickable", true);
            if (node.isCheckable()) item.put("checkable", true);
            if (node.isChecked()) item.put("checked", true);
            if (node.isFocused()) item.put("focused", true);
            if (node.isSelected()) item.put("selected", true);
            if (node.isScrollable()) item.put("scrollable", true);
            items.put(item);
            parent = id;
        }
        for (int i = 0; i < node.getChildCount() && seen.size() < LIMIT; ++i) {
            AccessibilityNodeInfo child = node.getChild(i);
            if (child != null) visit(child, parent, screen, seen, items, depth + 1, viewport, record);
        }
    }
}

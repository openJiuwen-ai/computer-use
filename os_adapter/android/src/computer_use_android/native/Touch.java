// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
package org.openjiuwen.computeruse.android;

import android.graphics.Point;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;

import static org.openjiuwen.computeruse.android.Driver.reject;

/** One monotonic device clock, one event stream. Never split a move across ADB calls. */
final class Touch {
    private static final int DOWN = 1, MOVE = 2, HOLD = 3, UP = 4;
    private static final int SAMPLE_MS = 10;
    private final Driver driver;
    private final JSONObject request;
    private final Driver.Screen screen;
    private final ArrayList<Finger> active = new ArrayList<>();
    private final ArrayList<Finger> fingers = new ArrayList<>();
    private long downTime;
    private long eventTime;
    private long clockOrigin;
    boolean progressed;

    Touch(Driver driver, JSONObject request, Driver.Screen screen) {
        this.driver = driver;
        this.request = request;
        this.screen = screen;
    }

    static Point point(Object value, Driver driver, Driver.Screen screen) throws Exception {
        if (value instanceof String) {
            AccessibilityNodeInfo node = driver.nodes.resolve((String) value, screen);
            if (!node.isEnabled()) throw reject("Gesture target is disabled");
            Rect r = Nodes.bounds(node, screen);
            if (r.isEmpty()) throw reject("Gesture target no longer visible");
            return new Point(r.centerX(), r.centerY());
        }
        if (!(value instanceof JSONArray)) throw reject("Invalid gesture endpoint");
        JSONArray xy = (JSONArray) value;
        double x = xy.getDouble(0), y = xy.getDouble(1);
        if (!(x >= 0 && x < screen.size.x && y >= 0 && y < screen.size.y)) {
            throw reject("Point outside Android display");
        }
        return new Point((int) x, (int) y);
    }

    /** Every contact and endpoint must be usable before the first event is sent. */
    void perform(JSONArray tracks) throws Exception {
        if (tracks.length() < 1 || tracks.length() > 16) throw reject("Invalid Android touch count");
        HashMap<String, Point> locations = new HashMap<>();
        for (int i = 0; i < tracks.length(); ++i) {
            JSONArray track = tracks.getJSONArray(i);
            Finger finger = new Finger(i);
            boolean held = false;
            int previous = 0;
            for (int j = 0; j < track.length(); ++j) {
                JSONObject event = track.getJSONObject(j);
                int kind;
                switch (event.getString("kind")) {
                    case "down": kind = DOWN; break;
                    case "move": kind = MOVE; break;
                    case "hold": kind = HOLD; break;
                    case "up": kind = UP; break;
                    default: throw reject("Unknown touch phase");
                }
                int t = event.getInt("at");
                if ((kind == DOWN) == held || t < previous || t >= 25000 ||
                        (t == previous && (kind == MOVE || kind == HOLD))) throw reject("Invalid touch timeline");
                Point p = null;
                String node = null;
                if (kind == DOWN || kind == MOVE) {
                    Object value = event.get("point");
                    if (value instanceof String) node = (String) value;
                    p = locations.get(value);
                    if (p == null) {
                        p = point(value, driver, screen);
                        if (value instanceof String) locations.put((String) value, p);
                    }
                }
                finger.add(kind, t, p, node);
                previous = t;
                held = kind != UP;
            }
            if (held || track.length() == 0) throw reject("Unbalanced gesture");
            fingers.add(finger);
        }
        play();
    }

    void stroke(Point start, Point end, int duration, int press, int rest) throws Exception {
        Finger finger = new Finger(0);
        fingers.add(finger);
        finger.add(DOWN, 0, start);
        if (press > 0) finger.add(HOLD, press, null);
        if (!start.equals(end)) {
            if (rest > 0) {
                finger.add(MOVE, press + duration / 5, between(start, end, .12f));
                finger.add(MOVE, press + duration * 4 / 5, between(start, end, .88f));
            }
            finger.add(MOVE, press + duration, end);
            if (rest > 0) finger.add(HOLD, press + duration + rest, null);
        }
        finger.add(UP, press + duration + rest, null);
        play();
    }

    private static Point between(Point from, Point to, float fraction) {
        return new Point(Math.round(from.x + (to.x - from.x) * fraction),
                Math.round(from.y + (to.y - from.y) * fraction));
    }

    private static final class Frame {
        final int kind, at;
        final Point point;
        final String node;
        Frame(int kind, int at, Point point, String node) {
            this.kind = kind;
            this.at = at;
            this.point = point;
            this.node = node;
        }
    }

    private static final class Finger {
        final ArrayList<Frame> frames = new ArrayList<>();
        final MotionEvent.PointerProperties identity = new MotionEvent.PointerProperties();
        final MotionEvent.PointerCoords coords = new MotionEvent.PointerCoords();
        int index;

        Finger(int id) {
            identity.id = id;
            identity.toolType = MotionEvent.TOOL_TYPE_FINGER;
            coords.size = 1;
            coords.pressure = 1;
        }

        void add(int kind, int at, Point point) {
            add(kind, at, point, null);
        }

        void add(int kind, int at, Point point, String node) {
            frames.add(new Frame(kind, at, point == null ? frames.get(frames.size()-1).point : point, node));
        }

        Frame next() { return index < frames.size() ? frames.get(index) : null; }

        void position(int time) {
            Frame b = next();
            Frame a = frames.get(index-1);
            if (b == null || b.kind != MOVE) {
                coords.x = a.point.x;
                coords.y = a.point.y;
                return;
            }
            float f = (float)(time - a.at) / (b.at - a.at);
            coords.x = a.point.x + f * (b.point.x - a.point.x);
            coords.y = a.point.y + f * (b.point.y - a.point.y);
        }
    }

    private void play() throws Exception {
        driver.checked(request);
        long start = SystemClock.uptimeMillis();
        clockOrigin = start;
        int previous = 0;
        try {
            while (true) {
                int now = (int)(SystemClock.uptimeMillis() - clockOrigin);
                int boundary = Integer.MAX_VALUE;
                int interpolateUntil = -1;
                for (Finger f : fingers) {
                    Frame frame = f.next();
                    if (frame == null) continue;
                    boundary = Math.min(boundary, frame.at);
                    // Android's InputConsumer predicts motion for adjacent
                    // samples up to 20 ms apart and can keep that extrapolated
                    // coordinate through an entire stationary hold. Deliver
                    // the final vertex outside its prediction window.
                    if (frame.kind == MOVE) {
                        boolean rests = f.frames.get(f.index + 1).kind == HOLD;
                        interpolateUntil = Math.max(interpolateUntil, frame.at - (rests ? 22 : 0));
                    }
                }
                if (boundary == Integer.MAX_VALUE) {
                    HashSet<Point> points = new HashSet<>();
                    for (Finger f : fingers) {
                        Point down = null;
                        for (Frame frame : f.frames) {
                            if (frame.kind == DOWN) down = frame.point;
                            if (frame.kind == MOVE) {
                                points.add(down);
                                points.add(frame.point);
                            }
                        }
                    }
                    if (!points.isEmpty()) driver.motion = new Motion(screen, new ArrayList<>(points));
                    return;
                }
                // Missed interpolation samples may be skipped, vertices and
                // contact transitions cannot. No accumulated network sleeps.
                int t = now + SAMPLE_MS <= interpolateUntil ? Math.min(boundary, now + SAMPLE_MS) : boundary;
                driver.awaitTouch(t - now);
                t = (int)Math.min(boundary, SystemClock.uptimeMillis() - clockOrigin);
                boolean moving = t <= interpolateUntil;
                // Android 13's VelocityTracker treats a sample gap of 40 ms
                // as a stop. Preserve the last part of a moving segment after
                // a scheduling stall, without replaying its entire backlog,
                // extending a hold or sending another DOWN/UP.
                if (moving && t - previous > 3 * SAMPLE_MS) {
                    for (int at = t - 2 * SAMPLE_MS; at < t; at += SAMPLE_MS) {
                        eventTime = start + at;
                        update(at, true);
                    }
                }
                eventTime = start + t;
                update(t, moving);
                previous = t;
            }
        } catch (Exception error) {
            if (!active.isEmpty()) {
                try {
                    emit(MotionEvent.ACTION_CANCEL);
                } catch (RuntimeException ignored) {
                    throw new Driver.Failure("execution_unknown", "possible", "Android gesture cleanup unconfirmed");
                }
            }
            if (progressed && error instanceof Driver.Failure && "none".equals(((Driver.Failure)error).effect)) {
                throw new Driver.Failure(((Driver.Failure)error).code, "partial", error.getMessage());
            }
            throw error;
        }
    }

    private void refreshContact(int t) throws Exception {
        Driver.Screen current = driver.checked(request);
        // An earlier lift can cause a layout change in the same window.
        // Re-resolve only named endpoints of the next contact, together
        // before the first finger goes down. Never retarget a live path.
        HashSet<String> checked = new HashSet<>();
        for (Finger finger : fingers) {
            Frame next = finger.next();
            if (next == null || next.at != t || next.kind != DOWN) continue;
            for (int i = finger.index; i < finger.frames.size(); i++) {
                Frame frame = finger.frames.get(i);
                if (frame.kind == UP) break;
                if (frame.node != null && checked.add(frame.node)) {
                    Point updated = point(frame.node, driver, current);
                    frame.point.set(updated.x, updated.y);
                }
            }
        }
    }

    private void update(int t, boolean moving) throws Exception {
        for (Finger f : active) {
            Frame e = f.next();
            if (e.at == t && (e.kind == MOVE || e.kind == HOLD)) {
                f.index++;
                moving = true;
            }
            f.position(t);
        }
        if (moving && !active.isEmpty()) emit(MotionEvent.ACTION_MOVE);
        for (int i = active.size() - 1; i >= 0; --i) {
            Finger f = active.get(i);
            if (f.next().at != t || f.next().kind != UP) continue;
            emit(active.size() == 1 ? MotionEvent.ACTION_UP : MotionEvent.ACTION_POINTER_UP |
                    (i << MotionEvent.ACTION_POINTER_INDEX_SHIFT));
            active.remove(i);
            f.index++;
        }
        for (Finger f : fingers) {
            Frame e = f.next();
            if (e == null || e.at != t || e.kind != DOWN) continue;
            // A second tap may have changed the foreground. Never continue a
            // new contact in another window or after a rotation.
            if (active.isEmpty()) {
                if (progressed || t > 0) refreshContact(t);
                downTime = eventTime;
            }
            f.index++;
            f.position(t);
            int index = active.size();
            active.add(f);
            emit(index == 0 ? MotionEvent.ACTION_DOWN : MotionEvent.ACTION_POINTER_DOWN |
                    (index << MotionEvent.ACTION_POINTER_INDEX_SHIFT));
            // UiAutomation synchronizes WindowManager transactions *before*
            // delivering ACTION_DOWN. Never spend part of a stroke waiting
            // for that window transition. The event stream keeps its own
            // monotone downTime relative to the original DOWN timestamp.
            if (index == 0) clockOrigin = SystemClock.uptimeMillis() - t;
        }
    }

    private void emit(int action) {
        int count = active.size();
        MotionEvent.PointerProperties[] properties = new MotionEvent.PointerProperties[count];
        MotionEvent.PointerCoords[] coords = new MotionEvent.PointerCoords[count];
        for (int i = 0; i < count; ++i) {
            properties[i] = active.get(i).identity;
            coords[i] = active.get(i).coords;
        }
        MotionEvent event = MotionEvent.obtain(downTime, eventTime, action, count, properties, coords,
                0, 0, 1f, 1f, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, 0);
        try {
            // Preserve the device clock across input-queue stalls. Android
            // serializes the stream. Drain it at final lift and cancellation.
            boolean drain = action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL;
            if (!driver.ui.injectInputEvent(event, drain)) throw reject("Android rejected the touch event");
            progressed = true;
        } finally {
            event.recycle();
        }
    }
}

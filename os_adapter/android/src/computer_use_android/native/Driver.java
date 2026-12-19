// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
package org.openjiuwen.computeruse.android;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Instrumentation;
import android.app.KeyguardManager;
import android.app.UiAutomation;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.Point;
import android.graphics.Rect;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.os.PowerManager;
import android.os.SystemClock;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructPollfd;
import android.util.Base64;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.EOFException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.TimeoutException;

/** One local, serial instrumentation session. No exported Android components. */
public final class Driver extends Instrumentation {
    private String socketName;
    private String preparation;
    UiAutomation ui;
    final Nodes nodes = new Nodes();
    Motion motion;
    private final StructPollfd[] peer = { new StructPollfd() };
    private PowerManager.WakeLock light;

    @Override public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        socketName = arguments.getString("socket");
        start();
    }

    @Override public void onStart() {
        Bundle status = new Bundle();
        try (LocalServerSocket server = new LocalServerSocket(socketName)) {
            ui = getUiAutomation(UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES);
            AccessibilityServiceInfo info = ui.getServiceInfo();
            info.flags |= AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS
                    | AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS
                    | AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS;
            ui.setServiceInfo(info);
            status.putString("cua_ready", "1");
            sendStatus(1, status);
            try (LocalSocket client = server.accept()) {
                int uid = client.getPeerCredentials().getUid();
                if (uid != 2000 && uid != 0) throw new SecurityException("ADB peer required");
                serve(client);
            }
        } catch (Exception e) {
            // No arguments, screen data or typed values in the instrumentation transcript.
            status.putString("cua_error", e.getClass().getSimpleName());
        } finally {
            releaseLight();
            finish(0, status);
        }
    }

    private void serve(LocalSocket socket) throws Exception {
        peer[0].fd = socket.getFileDescriptor();
        peer[0].events = (short) OsConstants.POLLIN;
        DataInputStream input = new DataInputStream(socket.getInputStream());
        DataOutputStream output = new DataOutputStream(socket.getOutputStream());
        output.writeBytes("CUA/1\n");
        output.flush();
        while (true) {
            int size;
            try {
                // Keep the lease bounded even if the host stops responding.
                while (light != null && Os.poll(peer, 30_000) == 0) keepLight();
                size = input.readInt();
            } catch (EOFException done) {
                return;
            }
            if (size <= 0 || size > 16 * 1024 * 1024) return;
            byte[] bytes = new byte[size];
            input.readFully(bytes);
            JSONObject request = new JSONObject(new String(bytes, StandardCharsets.UTF_8));
            JSONObject response = new JSONObject();
            preparation = "";
            try {
                response.put("result", dispatch(request));
            } catch (Failure failure) {
                response.put("error", failure.json().put("preparation", preparation));
            } catch (Exception error) {
                String command = request.getString("command");
                boolean write = "input".equals(command) || !preparation.isEmpty();
                response.put("error", new Failure(write ? "execution_unknown" : "execution_failed",
                        write ? "possible" : "none", error.getClass().getSimpleName()).json()
                        .put("preparation", preparation));
            }
            byte[] result = response.toString().getBytes(StandardCharsets.UTF_8);
            output.writeInt(result.length);
            output.write(result);
            output.flush();
        }
    }

    void awaitTouch(int delay) throws Exception {
        // The stream has a single request in flight. A closed ADB stream
        // must interrupt a hold too, before it becomes an unintended lift.
        if (Os.poll(peer, Math.max(0, delay)) > 0) throw reject("Touch session disconnected");
    }

    private boolean interactive() {
        return getContext().getSystemService(PowerManager.class).isInteractive()
                && !getContext().getSystemService(KeyguardManager.class).isDeviceLocked();
    }

    @SuppressWarnings("deprecation")
    private void keepLight() {
        // Instrumentation has no Activity of its own on which to set
        // KEEP_SCREEN_ON. Do not request ACQUIRE_CAUSES_WAKEUP or write settings.
        if (!interactive()) {
            releaseLight();
            return;
        }
        try {
            if (light == null) {
                PowerManager pm = getContext().getSystemService(PowerManager.class);
                light = pm.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK, "ComputerUse:Foreground");
                light.setReferenceCounted(false);
            }
            light.acquire(90_000);
        } catch (SecurityException unavailable) {
            releaseLight();
        }
    }

    private void releaseLight() {
        if (light != null && light.isHeld()) light.release();
        light = null;
    }

    static final class Failure extends RuntimeException {
        final String code, effect;
        Failure(String code, String effect, String message) {
            super(message);
            this.code = code;
            this.effect = effect;
        }
        JSONObject json() throws Exception {
            return new JSONObject().put("code", code).put("effect", effect).put("detail", getMessage());
        }
    }

    static Failure reject(String reason) {
        return new Failure("input_unavailable", "none", reason);
    }

    static Failure stale(String reason) {
        return new Failure("stale_target", "none", reason);
    }

    private Object dispatch(JSONObject req) throws Exception {
        String command = req.getString("command");
        if ("apps".equals(command)) return apps();
        if ("release".equals(command)) {
            releaseLight();
            return new JSONObject();
        }
        if (req.optBoolean("keepAwake")) keepLight();
        boolean currentDisplay = req.isNull("package");
        Screen screen = prepare(req);
        JSONObject result;
        switch (command) {
            case "observe": return observe(req, screen, currentDisplay);
            case "text":
                result = new JSONObject().put("text", Nodes.text(nodes.resolve(req.getString("node"), screen)));
                break;
            case "input": result = new Input(this, req).run(); break;
            default: throw new Failure("unsupported_operation", "none", "Unknown Android command");
        }
        return result.put("screen", screen.json().put("preparation", preparation));
    }

    /** Single foreground stage. A device command follows the screen, a read-back never launches. */
    private Screen prepare(JSONObject req) throws Exception {
        Motion previous = motion;
        motion = null;
        if (previous != null && previous.pending()) {
            if (!previous.settle(this)) req.put("moving", true);
        } else if (req.optBoolean("settle")) {
            settle();
        }
        Screen screen = current();
        if (!req.isNull("package") && !screen.name.equals(req.getString("package"))) {
            if (!req.getBoolean("activate")) {
                throw new Failure("observation_incomplete", "none", "Foreground is now " + screen.name);
            }
            String pkg = req.getString("package");
            if (!interactive()) throw reject("Unlock the Android device before opening an app");
            screen = activate(pkg, !req.isNull("window"));
            if (!screen.name.equals(pkg)) throw reject("Foreground is " + screen.name + ". Inspect phone.read().");
        }
        if (!req.isNull("window") && !screen.window.equals(req.getString("window"))) {
            throw stale("The Android window owning this target has changed");
        }
        req.put("package", screen.name).put("window", screen.window);
        if (!req.has("size")) req.put("size", new JSONArray().put(screen.size.x).put(screen.size.y));
        return screen;
    }

    static final class Screen {
        final String name, window;
        final Point size;
        final AccessibilityNodeInfo root;
        Screen(String name, String window, Point size, AccessibilityNodeInfo root) {
            this.name = name;
            this.window = window;
            this.size = size;
            this.root = root;
        }
        JSONObject json() throws Exception {
            return new JSONObject().put("package", name).put("window", window)
                    .put("size", new JSONArray().put(size.x).put(size.y));
        }
    }

    Screen current() {
        AccessibilityNodeInfo root = ui.getRootInActiveWindow();
        int id = -1;
        if (root == null) {
            for (AccessibilityWindowInfo window : ui.getWindows()) {
                if (window.isFocused()) {
                    id = window.getId();
                    root = window.getRoot();
                    break;
                }
            }
        }
        Point size = new Point();
        getContext().getSystemService(WindowManager.class).getDefaultDisplay().getRealSize(size);
        if (root != null) id = root.getWindowId();
        String name = root != null && root.getPackageName() != null ? root.getPackageName().toString() : "screen";
        return new Screen(name, Integer.toString(id), size, root);
    }

    String geometry(Screen screen) {
        int rotation = getContext().getSystemService(WindowManager.class).getDefaultDisplay().getRotation();
        // An activity can handle density or fold changes in place: the
        // physical screen, process and accessibility window id all survive.
        int density = getContext().getResources().getDisplayMetrics().densityDpi;
        StringBuilder result = new StringBuilder(screen.name).append('/').append(screen.window)
                .append('/').append(rotation).append('/').append(density);
        // Use window geometry, never scroll offsets or a focused child's bounds.
        // Keyboards may either resize the application or cover part of it.
        String viewport = "";
        for (AccessibilityWindowInfo w : ui.getWindows()) {
            boolean ime = w.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD;
            if (!ime && !Integer.toString(w.getId()).equals(screen.window)) continue;
            Rect bounds = new Rect();
            w.getBoundsInScreen(bounds);
            if (bounds.isEmpty()) continue;
            if (ime) result.append("/ime").append(bounds.flattenToString());
            else viewport = bounds.flattenToString();
        }
        return result.append("/app").append(viewport).toString();
    }

    static String sharedGeometry(String first, String second) {
        // getWindows() can omit the active root's bounds during a transition.
        // Keep the known viewport, but never drop a conflict in two reported
        // rectangles or in the window, orientation, density or keyboard.
        if (first.equals(second)) return first;
        if (first.endsWith("/app") && second.startsWith(first)) return second;
        if (second.endsWith("/app") && first.startsWith(second)) return first;
        return null;
    }

    Screen checked(JSONObject req) throws Exception {
        Screen screen = current();
        if (!screen.name.equals(req.getString("package")) || !screen.window.equals(req.getString("window"))) {
            throw stale("The foreground Android window changed before dispatch");
        }
        if (req.has("captureGeometry") && sharedGeometry(req.getString("captureGeometry"), geometry(screen)) == null) {
            throw stale("The Android foreground, display layout or keyboard changed. Read the screen again.");
        }
        if (!interactive()) {
            throw reject("Wake and unlock the Android device before sending input");
        }
        JSONArray size = req.getJSONArray("size");
        if (screen.size.x != size.getInt(0) || screen.size.y != size.getInt(1)) {
            throw stale("The Android display changed before dispatch");
        }
        return screen;
    }

    private String shell(String command) throws Exception {
        try (InputStream stream = new ParcelFileDescriptor.AutoCloseInputStream(ui.executeShellCommand(command))) {
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int count;
            while ((count = stream.read(buffer)) != -1) output.write(buffer, 0, count);
            return output.toString("UTF-8").trim();
        }
    }

    private JSONArray apps() throws Exception {
        PackageManager pm = getContext().getPackageManager();
        Intent launcher = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        Set<String> running = new HashSet<>(Arrays.asList(shell("ps -A -o NAME").split("\\s+")));
        Set<String> seen = new HashSet<>();
        JSONArray list = new JSONArray();
        for (ResolveInfo info : pm.queryIntentActivities(launcher, 0)) {
            String pkg = info.activityInfo.packageName;
            if (!seen.add(pkg)) continue;
            list.put(new JSONObject().put("id", pkg).put("identifier", pkg)
                    .put("displayName", info.loadLabel(pm).toString())
                    .put("isRunning", running.contains(pkg) || running.contains(info.activityInfo.processName)));
        }
        return list;
    }

    private Screen activate(String pkg, boolean bound) throws Exception {
        if (!pkg.matches("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z][A-Za-z0-9_]*)+"))
            throw new Failure("application_not_found", "none", "Invalid application package");
        Screen screen = current();
        if (screen.name.equals(pkg)) return screen;
        PackageManager pm = getContext().getPackageManager();
        Intent intent = pm.getLaunchIntentForPackage(pkg);
        if (intent == null) throw new Failure("application_not_found", "none", "No launchable Android activity");
        String process = pm.getActivityInfo(intent.getComponent(), 0).processName;
        if (bound && !Arrays.asList(shell("ps -A -o NAME").split("\\s+")).contains(process)) {
            throw stale("The app owning this element has exited");
        }
        // An implicit package intent also requires CATEGORY_DEFAULT, which many launchers omit.
        // Use exactly the component chosen by PackageManager for this package.
        int flags = Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED;
        String result = shell("am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER"
                + " -f " + flags + " -n " + intent.getComponent().flattenToString());
        if (result.contains("Error:") || result.contains("Exception")) throw reject("Android could not open the app");
        preparation = "Activated " + pkg;
        long until = SystemClock.uptimeMillis() + 5000;
        do {
            SystemClock.sleep(50);
            screen = current();
            if (screen.name.equals(pkg)) {
                settle();
                return launchFrame(pkg, until);
            }
        } while (SystemClock.uptimeMillis() < until);
        return screen;
    }

    private static boolean transformed(Rect rect, Point size) {
        return (rect.width() == size.x && rect.left != 0)
                || (rect.height() == size.y && rect.top != 0)
                || (rect.left > 0 && rect.top > 0 && rect.right < size.x && rect.bottom < size.y);
    }

    private Screen launchFrame(String pkg, long deadline) {
        // During a launch the active root and the accessibility window can
        // independently report a translated or scaled frame even after idle.
        // Reacquire only here. A lasting nonstandard layout remains usable.
        long until = Math.min(deadline, SystemClock.uptimeMillis() + 1100);
        Rect rect = new Rect();
        while (true) {
            Screen s = current();
            if (s.root == null || !pkg.equals(s.name)) return s;
            if (SystemClock.uptimeMillis() >= until) break;
            s.root.getBoundsInScreen(rect);
            boolean displaced = transformed(rect, s.size);
            boolean reported = false;
            for (AccessibilityWindowInfo w : ui.getWindows()) {
                if (w.getId() != s.root.getWindowId()) continue;
                w.getBoundsInScreen(rect);
                reported = !rect.isEmpty();
                displaced |= transformed(rect, s.size);
                break;
            }
            // The root can appear before the window's first animation frame.
            // Give it time to arrive, without requiring a window report on
            // normal reads or when the launch budget is exhausted.
            if (reported && !displaced) break;
            SystemClock.sleep(40);
        }
        // Descendants may still carry the old transform after the root
        // settles. On API 33 reapplying this UiAutomation connection's own
        // configuration clears its cache. Do this just once per activation.
        AccessibilityServiceInfo own = ui.getServiceInfo();
        if (own != null) ui.setServiceInfo(own);
        return current();
    }

    private void settle() {
        try {
            ui.waitForIdle(90, 650);
        } catch (TimeoutException ignored) {
            // Animating screens are still observable.
        }
    }

    private JSONObject observe(JSONObject req, Screen screen, boolean currentDisplay) throws Exception {
        // The active root can disappear between two Android activities. Only reacquire the
        // observation. Never launch an app or replay a write during a transition.
        boolean pixels = !"tree".equals(req.getString("view"));
        for (int attempt = 0; ; ++attempt) {
            String basis = pixels ? geometry(screen) : null;
            JSONObject frame = snapshot(req, screen);
            Screen after = current();
            if (pixels) basis = sharedGeometry(basis, geometry(after));
            boolean same = screen.window.equals(after.window) && screen.name.equals(after.name)
                    && screen.size.equals(after.size) && (!pixels || basis != null);
            boolean empty = frame.optBoolean("placeholder", false);
            if (same && (!empty || attempt == 4 || !req.isNull("node"))) {
                if (req.optBoolean("moving")) frame.put("motion", "moving");
                return frame.put("screen", screen.json().put("preparation", preparation).put("geometry", basis));
            }
            if (attempt == 4 || !req.isNull("node")) throw stale("The window changed during Android observation");
            SystemClock.sleep(45L << attempt);
            screen = current();
            if (!currentDisplay && !screen.name.equals(req.getString("package"))) {
                throw new Failure("observation_incomplete", "none", "Foreground changed to " + screen.name);
            }
        }
    }

    private JSONObject snapshot(JSONObject req, Screen screen) throws Exception {
        String view = req.getString("view");
        JSONObject result = new JSONObject();
        if (!"image".equals(view)) {
            AccessibilityNodeInfo root = req.isNull("node") ? screen.root : nodes.resolve(req.getString("node"), screen);
            nodes.snapshot(root, screen, result);
        }
        if (!"tree".equals(view)) {
            Bitmap image = ui.takeScreenshot();
            if (image != null) {
                try {
                    ByteArrayOutputStream output = new ByteArrayOutputStream();
                    if (image.compress(Bitmap.CompressFormat.PNG, 100, output)) {
                        result.put("png", Base64.encodeToString(output.toByteArray(), Base64.NO_WRAP));
                    }
                } finally {
                    image.recycle();
                }
            }
        }
        return result;
    }
}

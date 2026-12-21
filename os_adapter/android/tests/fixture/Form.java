// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
package org.openjiuwen.androidfixture;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.res.Configuration;
import android.os.Bundle;
import android.provider.Settings;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.MotionEvent;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.NumberPicker;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;

public final class Form extends Activity {
    private EditText a, b, redirect;
    private LinearLayout form;
    private int saved, canceled;
    private String html = "";
    private int peak, active, lastX, lastY, downCount, upCount;
    private long duration, together, arrived, shared, wall, overlap;
    private boolean turn;
    private int offset;
    private int selection = 25;
    private int density;

    private void persist() {
        try (FileOutputStream out = openFileOutput("state", MODE_PRIVATE)) {
            JSONObject data = new JSONObject().put("a", a.getText().toString()).put("b", b.getText().toString())
                    .put("redirect", redirect.getText().toString()).put("saved", saved)
                    .put("canceled", canceled).put("html", html).put("peak", peak).put("active", active)
                    .put("lastX", lastX).put("lastY", lastY).put("duration", duration).put("together", together)
                    .put("wall", wall).put("overlap", overlap).put("downs", downCount).put("ups", upCount)
                    .put("turn", turn).put("offset", offset).put("selection", selection);
            out.write(data.toString().getBytes(StandardCharsets.UTF_8));
        } catch (Exception error) {
            throw new RuntimeException(error);
        }
    }

    private EditText field(String hint) {
        EditText edit = new EditText(this);
        edit.setHint(hint);
        edit.setSingleLine();
        edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable value) { persist(); }
        });
        form.addView(edit);
        return edit;
    }

    private Button button(String label, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setOnClickListener(listener);
        form.addView(button);
        return button;
    }

    @Override public void onConfigurationChanged(Configuration config) {
        super.onConfigurationChanged(config);
        // The activity handles its own density-dependent layout, retaining
        // both the window id and the "Save once" button.
        if (config.densityDpi != density) {
            density = config.densityDpi;
            form.setPadding(0, density / 2, 0, 0);
        }
    }

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        density = getResources().getConfiguration().densityDpi;
        form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(form);
        setContentView(scroll);
        a = field("First");
        b = field("Second");
        redirect = field("Redirect");
        redirect.setOnClickListener(v -> b.requestFocus());
        button("Save once", v -> { saved++; persist(); });
        button("Cancel only", v -> { canceled++; persist(); });
        button("Move first", v -> {
            form.removeView(a);
            form.addView(a, 2);
            a.setSelection(a.length() / 2);
        });
        button("Select part", v -> {
            a.requestFocus();
            a.setSelection(1, 3);
        });
        button("Show dialog", v -> new AlertDialog.Builder(this).setTitle("Modal active")
                .setPositiveButton("Continue", null).show());
        button("Open settings", v -> startActivity(new Intent(Settings.ACTION_SETTINGS)));
        button("Web form", v -> showWeb(false));
        button("Edge form", v -> showWeb(true));
        button("Touch lab", v -> laboratory());
        for (int i = 0; i < 36; i++) {
            TextView line = new TextView(this);
            line.setText("Line " + i);
            line.setTextSize(26);
            form.addView(line);
        }
        persist();
    }

    private void laboratory() {
        LinearLayout lab = new LinearLayout(this);
        lab.setOrientation(LinearLayout.VERTICAL);
        TextView pad = new TextView(this);
        pad.setText("Touch pad");
        pad.setOnTouchListener((view, e) -> {
            int kind = e.getActionMasked();
            long at = e.getEventTime() - e.getDownTime();
            active = e.getPointerCount();
            peak = Math.max(peak, active);
            if (kind == MotionEvent.ACTION_DOWN || kind == MotionEvent.ACTION_POINTER_DOWN) {
                downCount++;
                if (kind == MotionEvent.ACTION_POINTER_DOWN) {
                    together = at;
                    shared = android.os.SystemClock.uptimeMillis();
                } else {
                    arrived = android.os.SystemClock.uptimeMillis();
                    persist();
                }
            } else if (kind == MotionEvent.ACTION_UP || kind == MotionEvent.ACTION_POINTER_UP) {
                upCount++;
                active--;
                if (kind == MotionEvent.ACTION_POINTER_UP) {
                    together = at - together;
                    overlap = android.os.SystemClock.uptimeMillis() - shared;
                }
                if (kind == MotionEvent.ACTION_UP) {
                    duration = at;
                    wall = android.os.SystemClock.uptimeMillis() - arrived;
                    lastX = (int) e.getRawX();
                    lastY = (int) e.getRawY();
                    pad.setText("Lifted " + upCount);
                    persist();
                }
            } else if (kind == MotionEvent.ACTION_CANCEL) {
                active = 0;
                canceled++;
                persist();
            } else if (kind == MotionEvent.ACTION_MOVE && e.getRawX() > 760 && e.getRawY() < 520) {
                turn = true;
            }
            return true;
        });
        lab.addView(pad, new LinearLayout.LayoutParams(-1, 900));
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        ScrollView scroll = new ScrollView(this);
        scroll.setContentDescription("Mini list");
        for (int i=0; i<48; ++i) {
            TextView row = new TextView(this);
            row.setText("Item " + i);
            column.addView(row, new LinearLayout.LayoutParams(-1, 100));
        }
        scroll.addView(column);
        scroll.setOnScrollChangeListener((v,x,y,oldX,oldY) -> { offset=y; persist(); });
        lab.addView(scroll, new LinearLayout.LayoutParams(-1, 600));
        // A row holder and its action are reused for another list record.
        LinearLayout holder = new LinearLayout(this);
        int[] index = {0};
        holder.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View item, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(item, info);
                info.setCollectionItemInfo(AccessibilityNodeInfo.CollectionItemInfo.obtain(index[0],1,0,1,false));
            }
        });
        holder.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        Button action = new Button(this);
        action.setText("Row action");
        action.setAllCaps(false);
        action.setOnClickListener(v -> { saved++; action.setText("Renamed"); persist(); });
        holder.addView(action);
        lab.addView(holder);
        Button next = new Button(this);
        next.setText("Reuse holder");
        next.setAllCaps(false);
        next.setOnClickListener(v -> {
            index[0]++;
            holder.setContentDescription("Row " + index[0]);
        });
        lab.addView(next);
        NumberPicker wheel = new NumberPicker(this);
        wheel.setMinValue(0);
        wheel.setMaxValue(59);
        wheel.setValue(selection);
        wheel.setOnValueChangedListener((view, before, after) -> { selection = after; persist(); });
        lab.addView(wheel, new LinearLayout.LayoutParams(320, 420));
        setContentView(lab);
    }

    private void showWeb(boolean edge) {
        WebView web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.setWebChromeClient(new android.webkit.WebChromeClient() {
            @Override public void onReceivedTitle(WebView view, String value) {
                html = value;
                persist();
            }
        });
        setContentView(web);
        if (edge) {
            // An unchanged editing control is scrolled out and then back into view while
            // its WebView resizes for the soft keyboard.
            web.loadDataWithBaseURL("https://fixture.invalid/",
                    "<meta name=viewport content='width=device-width'><style>*{margin:0;font-size:18px}</style>"
                    + "<div style='height:calc(100vh - 14px)'>Top of form</div>"
                    + "<input aria-label='Edge input' id='edge' style='height:44px' "
                    + "onfocus=\"scrollTo(0,0);setTimeout(()=>this.scrollIntoView(),240)\" "
                    + "oninput=\"document.title=this.value\">"
                    + "<div style='height:240vh'></div><button>Offscreen action</button>",
                    "text/html", "utf-8", null);
            return;
        }
        web.loadDataWithBaseURL("https://fixture.invalid/",
                "<meta name=viewport content='width=device-width'><title>initial</title>"
                + "<style>body{padding:20px}input,button{display:block;margin:12px;font-size:19px}</style>"
                + "<input aria-label='First web' id='a'><input aria-label='Second web' id='b'>"
                + "<button onclick=\"document.title=a.value+'|'+b.value\"><span>Submit web</span></button>",
                "text/html", "utf-8", null);
    }
}

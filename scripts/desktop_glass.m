// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
#import <AppKit/AppKit.h>
#include <node_api.h>

// Keep Electron's own content view, first responder and input handling intact.
// Only the AppKit backdrop below it draws outside the web compositor.
static napi_value install(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value arg, result;
    int32_t number;
    bool installed = false;
    if (@available(macOS 26.0, *)) {
        if (napi_get_cb_info(env, info, &argc, &arg, NULL, NULL) == napi_ok && argc == 1 &&
            napi_get_value_int32(env, arg, &number) == napi_ok) {
            NSView *host = [NSApp windowWithWindowNumber:number].contentView;
            if (host) {
                NSGlassEffectView *glass = [[NSGlassEffectView alloc] initWithFrame:host.bounds];
                glass.style = NSGlassEffectViewStyleClear;
                glass.cornerRadius = 19;
                glass.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
                [host addSubview:glass positioned:NSWindowBelow relativeTo:nil];
                installed = true;
            }
        }
    }
    napi_get_boolean(env, installed, &result);
    return result;
}

NAPI_MODULE_INIT() {
    napi_value function;
    napi_create_function(env, "install", NAPI_AUTO_LENGTH, install, NULL, &function);
    return function;
}

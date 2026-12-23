// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// One short-lived UITest extension per timed touch program. The UITest
// extension port is the public test surface from arkxtest/uitest/addon.
// A plan is fully parsed before calling any input function.
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

namespace {
struct Text {
    const char *data;
    size_t size;
};
struct Buffer {
    uint8_t *data;
    size_t capacity;
    size_t *size;
};
struct Functions {
    int (*call)(Text, Buffer, bool *);
    void (*callback)();
    int (*touch)(int, int, int);
    void (*reserved[5])();
};
struct UiTestPort {
    int (*version)(Buffer);
    void (*other[2])();
    int (*init)(Functions *);
};
Functions api{};
bool matrixTime = false;
char input[96], output[96];

int Open(const char *path, int mode) {
    int fd = open(path, mode | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return -1;
    struct stat info{};
    if (fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != getuid() || info.st_nlink != 1 ||
        (info.st_mode & 077) || (mode == O_WRONLY && info.st_size)) {
        close(fd);
        return -1;
    }
    return fd;
}

int64_t Now() {
    struct timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

// HDC removes the request if cancelled. Do not start more contacts after
// cancellation. Never wait the rest of a long hold to release the last one.
bool Until(int64_t deadline) {
    for (;;) {
        if (access(input, F_OK))
            return false;
        int64_t ms = deadline - Now();
        if (ms <= 0)
            return true;
        usleep((ms < 25 ? ms : 25) * 1000);
    }
}

struct Entry {
    int at, stage, x, y;
    int from, to, weight;
};
constexpr int Down = 1, Move = 2, Up = 3;

// Absolute offsets include gaps between lifted contacts. Anchor every
// phase to the device clock, never to the time a network message arrived.
const char *Single(const Entry *events, int count, int64_t start) {
    for (int i = 0; i < count; ++i) {
        const auto &e = events[i];
        if (!Until(start + e.at)) {
            if (i == 0)
                return "refused";
            if (api.touch(Up, events[i - 1].x, events[i - 1].y))
                return "unreleased";
            return "partial";
        }
        if (api.touch(e.stage, e.x, e.y)) {
            // Never repeat a possibly delivered UP. A failed MOVE still
            // owes a lift at the last successfully dispatched point.
            if (i && e.stage != Up && api.touch(Up, events[i - 1].x, events[i - 1].y))
                return "unreleased";
            return "unknown";
        }
    }
    return "complete";
}

// The private daemon serves precisely this extension. Read its object
// handles rather than assuming counters or reusing them across requests.
template <size_t N> bool Call(const char *method, const char *receiver, const char *args, char (&reply)[N]) {
    char request[256];
    int len = snprintf(request, sizeof(request), "{\"api\":\"%s\",\"this\":%s,\"args\":[%s]}", method, receiver, args);
    if (len < 0 || len >= int(sizeof(request)))
        return false;
    size_t size = 0;
    bool fatal = false;
    if (api.call({request, size_t(len)}, {reinterpret_cast<uint8_t *>(reply), N - 1, &size}, &fatal) || fatal ||
        size >= N)
        return false;
    reply[size] = 0;
    return true;
}

struct Anchor {
    int aid, x, y, slot;
    char component[48];
    char *text;
};

struct Block {
    int at;
    int fingers;
    int steps;
    Entry *events;
    char matrix[48];
    int count, image;
    Anchor *anchors;
};

bool PrepareMatrix(Block &batch) {
    if (!matrixTime)
        return false;
    char reply[128], args[112];
    unsigned id;
    auto &[at, fingers, steps, events, matrix, count, image, anchors] = batch;
    snprintf(args, sizeof(args), "%d,%d", fingers, steps);
    if (!Call("PointerMatrix.create", "null", args, reply) || sscanf(reply, "{\"result\":\"PointerMatrix#%u", &id) != 1)
        return false;
    snprintf(matrix, 48, "\"PointerMatrix#%u\"", id);
    for (int i = 0; i < fingers * steps; ++i) {
        const auto &e = events[i];
        // arkxtest MultiPointerAction::Decompose stores dwell in the high
        // word of a column. The last finger carries this frame's interval.
        int x = e.x + (e.at << 16);
        snprintf(args, sizeof(args), "%d,%d,{\"x\":%d,\"y\":%d}", i % fingers, i / fingers, x, e.y);
        if (!Call("PointerMatrix.setPoint", matrix, args, reply))
            return false;
    }
    return true;
}

bool ReadBlock(FILE *fp, Block &block, int &end) {
    auto &[at, fingers, steps, events, matrix, refs, image, anchors] = block;
    if (fscanf(fp, "%d%d%d%d%d", &at, &fingers, &steps, &refs, &image) != 5 || at < end || at >= 20000 || refs < 0 ||
        refs > 40000 || image < 0 || image > 1 || fingers < 1 || fingers > 10 || steps < 2 ||
        steps > (fingers > 1 ? 1000 : 40000))
        return false;
    if (refs) {
        anchors = static_cast<Anchor *>(calloc(refs + 1, sizeof(Anchor)));
        if (!anchors)
            return false;
        for (int i = 1; i <= refs; ++i) {
            auto &a = anchors[i];
            if (fscanf(fp, "%d%d%d%d", &a.aid, &a.x, &a.y, &a.slot) != 4 || a.aid < 0 || a.x < 0 || a.x > 65535 ||
                a.y < 0 || a.y > 65535)
                return false;
        }
    }
    int count = fingers * steps;
    events = static_cast<Entry *>(calloc(count, sizeof(Entry)));
    if (!events)
        return false;
    end = at;
    for (int i = 0; i < count; ++i) {
        auto &e = events[i];
        if (fscanf(fp, "%d%d%d%d", &e.at, &e.stage, &e.x, &e.y) != 4 || e.at < 0 || e.at >= 20000 || e.x < 0 ||
            e.x > 65535 || e.y < 0 || e.y > 65535)
            return false;
        if (refs && (fscanf(fp, "%d%d%d", &e.from, &e.to, &e.weight) != 3 || e.from < 0 || e.from > refs || e.to < 0 ||
                     e.to > refs || e.weight < 0 || e.weight > 10000))
            return false;
        if (fingers == 1) {
            int expected = !i ? Down : i == count - 1 ? Up : Move;
            if (e.stage != expected || e.at < end || (!i && e.at != at))
                return false;
            end = e.at;
        } else {
            if (e.stage != Move)
                return false;
            end += e.at;
        }
        if (end >= 20000)
            return false;
    }
    return true;
}

// Bind before the first press. UITest re-reads the retained widget in its
// original window. Re-running a label search here could silently retarget.
bool Bind(const char *driver, const char *bundle, Anchor &a) {
    char args[144], reply[128], selector[48];
    unsigned id;
    snprintf(args, sizeof(args), "%d", a.aid);
    if (!Call("On.accessibilityId", "\"On#seed\"", args, reply) || sscanf(reply, "{\"result\":\"On#%u", &id) != 1)
        return false;
    snprintf(selector, sizeof(selector), "\"On#%u\"", id);
    snprintf(args, sizeof(args), "\"%s\"", bundle);
    if (!Call("On.inWindow", selector, args, reply) || sscanf(reply, "{\"result\":\"On#%u", &id) != 1)
        return false;
    snprintf(selector, sizeof(selector), "\"On#%u\"", id);
    if (!Call("Driver.findComponent", driver, selector, reply) || sscanf(reply, "{\"result\":\"Component#%u", &id) != 1)
        return false;
    snprintf(a.component, sizeof(a.component), "\"Component#%u\"", id);
    if (a.slot) {
        char text[4096];
        if (!Call("Component.getText", a.component, "", text) || !(a.text = strdup(text)))
            return false;
    }
    return true;
}

bool Refresh(Block &b) {
    if (!b.count)
        return true;
    char reply[128], text[4096];
    bool moved = false;
    for (int i = 1; i <= b.count; ++i) {
        auto &a = b.anchors[i];
        if (a.text && (!Call("Component.getText", a.component, "", text) || strcmp(text, a.text)))
            return false;
        if (!Call("Component.isEnabled", a.component, "", reply) || strcmp(reply, "{\"result\":true}") ||
            !Call("Component.getBoundsCenter", a.component, "", reply))
            return false;
        const char *x = strstr(reply, "\"x\":"), *y = strstr(reply, "\"y\":");
        int u, v;
        if (!x || !y || sscanf(x + 4, "%d", &u) != 1 || sscanf(y + 4, "%d", &v) != 1 || u < 0 || u > 65535 || v < 0 ||
            v > 65535)
            return false;
        a.x = u - a.x;
        a.y = v - a.y;
        moved = moved || a.x || a.y;
    }
    if (!moved)
        return true;
    for (int i = 0; i < b.fingers * b.steps; ++i) {
        auto &e = b.events[i];
        const auto &from = b.anchors[e.from], &to = b.anchors[e.to];
        e.x += ((10000 - e.weight) * from.x + e.weight * to.x) / 10000;
        e.y += ((10000 - e.weight) * from.y + e.weight * to.y) / 10000;
        if (e.x < 0 || e.x > 65535 || e.y < 0 || e.y > 65535)
            return false;
    }
    return b.fingers == 1 || PrepareMatrix(b);
}

// An input method can present its own window without changing the
// application's bounds. Compare only for paths bound to an earlier frame.
bool SameLayout(const char *driver, const char *ime, char *previous) {
    char filter[192], reply[128];
    unsigned id;
    if (strcmp(ime, "-")) {
        snprintf(filter, sizeof(filter), "{\"bundleName\":\"%s\"}", ime);
        if (!Call("Driver.findWindow", driver, filter, reply))
            return true;
        if (sscanf(reply, "{\"result\":\"UiWindow#%u", &id) == 1) {
            snprintf(filter, sizeof(filter), "\"UiWindow#%u\"", id);
            if (!Call("UiWindow.getBounds", filter, "", reply))
                return true;
        }
    } else {
        // No IME configuration report. A SceneBoard keyboard panel is
        // still observable independently of the selected IME application.
        if (!Call("On.id", "\"On#seed\"", "\"keyboardPanel\",2", reply) ||
            sscanf(reply, "{\"result\":\"On#%u", &id) != 1)
            return true;
        snprintf(filter, sizeof(filter), "\"On#%u\"", id);
        if (!Call("On.type", filter, "\"WindowScene\"", reply) || sscanf(reply, "{\"result\":\"On#%u", &id) != 1)
            return true;
        snprintf(filter, sizeof(filter), "\"On#%u\"", id);
        if (!Call("Driver.findComponent", driver, filter, reply))
            return true;
        if (strstr(reply, "\"Component#"))
            strcpy(reply, "keyboard");
    }
    if (previous[0] && strcmp(reply, previous))
        return false;
    strcpy(previous, reply);
    return true;
}

bool SameFocus(const char *driver, const char *bundle, char *orientation) {
    char reply[128], filter[192];
    snprintf(filter, sizeof(filter), "{\"focused\":true,\"bundleName\":\"%s\"}", bundle);
    if (!Call("Driver.findWindow", driver, filter, reply) || !strstr(reply, "\"UiWindow#"))
        return false;
    if (Call("Driver.getDisplayRotation", driver, "", reply)) {
        if (orientation[0] && strcmp(reply, orientation))
            return false;
        strcpy(orientation, reply);
    }
    return true;
}

const char *Perform(Block *blocks, int n, const char *bundle, const char *ime) {
    char driver[48]{}, orientation[128]{}, keyboard[128]{}, reply[128], args[80];
    bool guarded = n > 1 || blocks[0].at || blocks[0].fingers > 1;
    if (guarded) {
        unsigned id;
        if (!Call("Driver.create", "null", "", reply) || sscanf(reply, "{\"result\":\"Driver#%u", &id) != 1)
            return "refused";
        snprintf(driver, sizeof(driver), "\"Driver#%u\"", id);
        for (int i = 0; i < n; ++i) {
            if (blocks[i].fingers > 1 && !PrepareMatrix(blocks[i]))
                return "refused";
            for (int j = 1; j <= blocks[i].count; ++j) {
                if (!Bind(driver, bundle, blocks[i].anchors[j]))
                    return "changed";
            }
            if (blocks[i].image && !keyboard[0])
                SameLayout(driver, ime, keyboard);
        }
    }
    // Bare display input has no application identity. An application-bound
    // sequence must not continue tapping another foreground after a transfer.
    guarded = guarded && strcmp(bundle, "display");
    if (guarded && !SameFocus(driver, bundle, orientation))
        return "changed";
    int64_t start = Now();
    for (int i = 0; i < n; ++i) {
        auto &b = blocks[i];
        if (!Until(start + b.at))
            return i ? "partial" : "refused";
        if (!Refresh(b) || (b.image && !SameLayout(driver, ime, keyboard)))
            return i ? "partial" : "changed";
        if (b.at && guarded && !SameFocus(driver, bundle, orientation))
            return i ? "partial" : "changed";
        // Rechecking a receiver can lengthen the gap but must never shorten
        // the contact or skip the stationary interval before release.
        start = Now() - b.at;
        if (b.fingers == 1) {
            const char *result = Single(b.events, b.steps, start);
            if (i && !strcmp(result, "refused"))
                return "partial";
            if (strcmp(result, "complete"))
                return result;
        } else {
            snprintf(args, sizeof(args), "%s,40000", b.matrix);
            if (access(input, F_OK))
                return i ? "partial" : "refused";
            if (!Call("Driver.injectMultiPointerAction", driver, args, reply) || strcmp(reply, "{\"result\":true}"))
                return "unknown";
        }
    }
    return "complete";
}

const char *Run(FILE *fp) {
    int n;
    char bundle[129], ime[129];
    if (fscanf(fp, "%128[A-Za-z0-9_.] %128[A-Za-z0-9_.-] %d", bundle, ime, &n) != 3 || n < 1 || n > 20000)
        return "refused";
    auto *blocks = static_cast<Block *>(calloc(n, sizeof(Block)));
    if (!blocks)
        return "refused";
    int end = 0, i = 0;
    for (; i < n && ReadBlock(fp, blocks[i], end); ++i) {
    }
    const char *result = i == n ? Perform(blocks, n, bundle, ime) : "refused";
    for (i = 0; i < n; ++i) {
        if (blocks[i].anchors) {
            for (int j = 1; j <= blocks[i].count; ++j)
                free(blocks[i].anchors[j].text);
            free(blocks[i].anchors);
        }
        free(blocks[i].events);
    }
    free(blocks);
    return result;
}
} // namespace

extern "C" __attribute__((visibility("default"))) int UiTestExtension_OnInit(UiTestPort port, size_t argc,
                                                                             char **argv) {
    if (argc != 1 || strlen(argv[0]) != 32 || strspn(argv[0], "0123456789abcdef") != 32)
        return -1;
    snprintf(input, sizeof(input), "/data/local/tmp/cua_%s.touch", argv[0]);
    snprintf(output, sizeof(output), "%s.done", input);
    // Encoding dwell into the high word is specific to arkxtest 7.
    // Never send encoded coordinates to an unverified implementation.
    uint8_t ver[64]{};
    size_t len = 0;
    matrixTime = !port.version({ver, sizeof(ver), &len}) && len > 2 && ver[0] == '7' && ver[1] == '.';
    return port.init(&api);
}

extern "C" __attribute__((visibility("default"))) int UiTestExtension_OnRun() {
    int source = Open(input, O_RDONLY);
    if (source < 0)
        return -1;
    FILE *fp = fdopen(source, "r");
    if (!fp) {
        close(source);
        return -1;
    }
    int done = Open(output, O_WRONLY);
    if (done < 0) {
        fclose(fp);
        return -1;
    }
    const char *result = Run(fp);
    fclose(fp);
    bool ok = write(done, result, strlen(result)) == ssize_t(strlen(result));
    close(done);
    return ok ? 0 : -1;
}

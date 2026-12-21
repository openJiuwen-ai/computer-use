// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// One invocation of the UITest extension produces one display frame. The
// system display service owns authorization, protected pixels and rotation.
#include <arpa/inet.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <zlib.h>

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <vector>

// OpenHarmony InnerKit ABI used by the ARM64 UITest process. The public NDK
// screenshot wrapper always sends a screenshot event. Resolve the platform's
// own implementation at load time; a missing symbol fails this extension only.
// See window_window_manager/interfaces/innerkits/dm/{dm_common,display_manager}.h
// and multimedia_image_framework/interfaces/innerkits/include/pixel_map.h.
namespace OHOS::Media {
enum class PixelFormat : int32_t { RGBA_8888 = 3, BGRA_8888 = 4 };
class PixelMap {
public:
    int32_t GetWidth();
    int32_t GetHeight();
    PixelFormat GetPixelFormat();
    uint32_t ReadPixels(const uint64_t &size, uint8_t *pixels);
};
}

namespace OHOS::Rosen {
enum class DmErrorCode : int32_t {};
struct CaptureOption {
    uint64_t displayId = 0;
    bool isNeedNotify = false;
    bool isNeedPointer = true;
    bool isCaptureFullOfScreen = false;
    uint32_t displayIntent = 0;
    std::vector<uint64_t> surfaceNodes, blackWindows;
    float scaleX = 1, scaleY = 1;
    int32_t rect[4] = {};
};
class DisplayManager {
public:
    static DisplayManager &GetInstance();
    std::shared_ptr<Media::PixelMap> GetScreenshotWithOption(const CaptureOption &, DmErrorCode *);
};
}

namespace {
// PNG chunks use network byte order. Retain native pixels including alpha.
bool Chunk(FILE *file, const char *name, const uint8_t *data, uint32_t size)
{
    const auto length = htonl(size);
    auto crc = crc32(0, reinterpret_cast<const Bytef *>(name), 4);
    const auto check = htonl(size ? crc32(crc, data, size) : crc);
    return fwrite(&length, 4, 1, file) && fwrite(name, 4, 1, file) &&
        (!size || fwrite(data, size, 1, file)) && fwrite(&check, 4, 1, file);
}

bool Encode(FILE *file, OHOS::Media::PixelMap &image)
{
    using OHOS::Media::PixelFormat;
    const int width = image.GetWidth(), height = image.GetHeight();
    const auto format = image.GetPixelFormat();
    if (width <= 0 || height <= 0 || int64_t(width) * height > INT32_MAX / 4 ||
        (format != PixelFormat::RGBA_8888 && format != PixelFormat::BGRA_8888)) {
        return false;
    }
    // ReadPixels removes DMA stride padding, including on phone widths that
    // aren't multiples of 16. Reserve one PNG filter byte before each row.
    const size_t stride = width * 4;
    const size_t size = (stride + 1) * height;
    std::unique_ptr<uint8_t[]> rows(new (std::nothrow) uint8_t[size]);
    if (!rows || image.ReadPixels(stride * height, rows.get() + height) != 0) {
        return false;
    }
    for (int y = 0; y < height; ++y) {
        auto *row = rows.get() + y * (stride + 1);
        memmove(row + 1, rows.get() + height + y * stride, stride);
        row[0] = 0;
        if (format == PixelFormat::BGRA_8888) {
            for (size_t x = 1; x < stride; x += 4) {
                std::swap(row[x], row[x + 2]);
            }
        }
    }
    uLongf length = compressBound(size);
    std::unique_ptr<uint8_t[]> compressed(new (std::nothrow) uint8_t[length]);
    if (!compressed || compress2(compressed.get(), &length, rows.get(), size, Z_BEST_SPEED) != Z_OK) {
        return false;
    }
    const uint32_t dimensions[] = {htonl(width), htonl(height)};
    uint8_t header[13] = {};
    memcpy(header, dimensions, sizeof(dimensions));
    header[8] = 8;
    header[9] = 6;
    return fwrite("\x89PNG\r\n\x1a\n", 8, 1, file) &&
        Chunk(file, "IHDR", header, sizeof(header)) && Chunk(file, "IDAT", compressed.get(), length) &&
        Chunk(file, "IEND", nullptr, 0);
}

// UITest passes its four-function UiTestPort by value. No input or event API
// is needed. Only a random token, never a caller-chosen pathname, is accepted.
struct UiTestPort { void (*functions[4])(); };
char path[80], done[88];

// UITest runs asynchronously. Only write to the caller's empty, private
// files. If the request was cancelled, never re-create a removed file.
int Output(const char *name)
{
    int fd = open(name, O_WRONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) {
        return -1;
    }
    struct stat info {};
    if (fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != getuid() || info.st_nlink != 1 ||
        (info.st_mode & 077) != 0 || info.st_size) {
        close(fd);
        return -1;
    }
    return fd;
}
}

extern "C" __attribute__((visibility("default"))) int UiTestExtension_OnInit(UiTestPort, size_t argc, char **argv)
{
    if (argc != 1 || strlen(argv[0]) != 32 || strspn(argv[0], "0123456789abcdef") != 32) {
        return -1;
    }
    snprintf(path, sizeof(path), "/data/local/tmp/cua_%s.frame", argv[0]);
    snprintf(done, sizeof(done), "%s.done", path);
    return 0;
}

extern "C" __attribute__((visibility("default"))) int UiTestExtension_OnRun()
{
    int fd = Output(path);
    if (fd < 0) {
        return -1;
    }
    FILE *file = fdopen(fd, "wb");
    if (!file) {
        close(fd);
        return -1;
    }
    using namespace OHOS::Rosen;
    DmErrorCode code {};
    auto image = DisplayManager::GetInstance().GetScreenshotWithOption(CaptureOption{}, &code);
    if (!image) {
        fprintf(file, "display:%d", int(code));
    } else if (!Encode(file, *image)) {
        fclose(file);
        return -1;
    }
    if (fclose(file)) {
        return -1;
    }
    // The shell can create and remove these files. UITest cannot rename
    // them on retail images. Signal completion only after the PNG is closed.
    int ready = Output(done);
    if (ready < 0) {
        return -1;
    }
    bool ok = write(ready, "1", 1) == 1;
    close(ready);
    return ok ? 0 : -1;
}

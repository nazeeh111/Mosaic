// A bounded CPU-only Qwen3-0.6B forward pass for a single exact GGUF layout.
// No command, code, prompt or model download interfaces. Dataset host supplies token IDs.
#include <math.h>
#include <stdlib.h>

#include <assert.h>
#include <stdint.h>
#include <string.h>

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#define ACCELERATE_NEW_LAPACK
#ifdef __APPLE__
#include <Accelerate/Accelerate.h>
#else
#include <cblas.h>
#define __fp16 _Float16
#endif
#define H 1024
#define F 3072
#define D 128
#define HN 16
#define KV 8
#define N 28
#define TOKENS 768
#define DICT 151936
typedef struct {
    size_t offset;
    int type;
} Matrix;
static const unsigned char *raw;
static size_t length;
static inline float halfval(const unsigned char *p) {
    __fp16 a;
    memcpy(&a, p, 2);
    return a;
}
static size_t bytes_per_row(unsigned k, int size) {
    switch (k) {
    case 0:
        return size * 4;
    case 1:
        return size * 2;
    case 12:
        return (size / 256) * 144;
    case 14:
        return (size / 256) * 210;
    default:
        abort();
    }
}
static void decode(Matrix mat, int from, int rows, int cols, float *out) {
    size_t row = bytes_per_row(mat.type, cols);
    assert(from >= 0 && rows >= 1 && cols % 128 == 0 && mat.offset + (from + rows) * row <= length);
    const unsigned char *s = raw + mat.offset + from * row;
    if (mat.type == 0) {
        memcpy(out, s, rows * row);
        return;
    }
    if (mat.type == 1) {
        for (int i = 0; i < rows * cols; i++)
            out[i] = halfval(s + 2 * i);
        return;
    }
    assert(cols % 256 == 0);
    for (int n = 0; n < rows * cols; n += 256, out += 256) {
        if (mat.type == 12) {
            const float d = halfval(s), base = halfval(s + 2);
            for (int j = 0; j < 8; j++) {
                int k = j & 3;
                int sc = j < 4 ? (s[4 + k] & 63) : (((s[4 + k] >> 6) << 4) | (s[12 + k] & 15));
                int z = j < 4 ? (s[8 + k] & 63) : (((s[8 + k] >> 6) << 4) | (s[12 + k] >> 4));
                const unsigned char *group = s + 16 + (j / 2) * 32;
                float a = d * sc, b = base * z;
                for (int i = 0; i < 32; i++)
                    out[32 * j + i] = a * ((group[i] >> (4 * (j & 1))) & 15) - b;
            }
            s += 144;
        } else {
            assert(mat.type == 14);
            float d = halfval(s + 208);
            for (int j = 0; j < 8; j++) {
                const unsigned char *lo = s + 32 * (j % 2) + 64 * (j / 4);
                const unsigned char *hi = s + 128 + 32 * (j / 4);
                int shift = 2 * (j % 4);
                for (int t = 0; t < 2; t++) {
                    float a = d * (int8_t)s[192 + 2 * j + t];
                    for (int i = t * 16; i < t * 16 + 16; i++) {
                        int low = (lo[i] >> (4 * ((j / 2) % 2))) & 15;
                        int high = ((hi[i] >> shift) & 3) << 4;
                        out[32 * j + i] = a * ((low + high) - 32);
                    }
                }
            }
            s += 210;
        }
    }
}
static void linear(float *input, Matrix layer, int n, int in, int out, float *target,
                   float *scratch) {
    decode(layer, 0, out, in, scratch);
    cblas_sgemm(CblasRowMajor, CblasNoTrans, CblasTrans, n, out, in, 1.0f, input, in, scratch, in,
                0, target, out);
}
static void norm(float *x, Matrix layer, int n, int width, float *target) {
    float w[H];
    decode(layer, 0, 1, width, w);
    for (int i = 0; i < n; i++) {
        float ss = 0;
        for (int c = 0; c < width; c++)
            ss += x[c] * x[c];
        float scale = 1.0f / sqrtf(1e-6f + ss / width);
        for (int c = 0; c < width; c++)
            target[c] = x[c] * scale * w[c];
        target += width;
        x += width;
    }
}
static void rotate(float *x, int steps, int heads) {
    for (int t = 0; t < steps; t++) {
        for (int k = 0; k < D / 2; k++) {
            float angle = t * powf(1e6f, -2.0f * k / D);
            float sn = sinf(angle), cs = cosf(angle);
            for (int h = 0; h < heads; h++) {
                float *v = x + D * (t * heads + h);
                float l = v[k], r = v[k + D / 2];
                v[k] = l * cs - r * sn;
                v[k + D / 2] = r * cs + l * sn;
            }
        }
    }
}
static void attend(int t, float *q, float *k, float *v, float *result, float *weights) {
    rotate(q, t, HN);
    rotate(k, t, KV);
    for (int h = 0; h < HN; h++) {
        float *attn = weights;
        const int j = h / (HN / KV);
        cblas_sgemm(CblasRowMajor, CblasNoTrans, CblasTrans, t, t, D, 1 / sqrtf(D), q + h * D,
                    HN * D, k + j * D, KV * D, 0, attn, t);
        for (int i = 0; i < t; i++) {
            float m = attn[0], s = 0;
            for (int p = 1; p <= i; p++)
                m = fmaxf(m, attn[p]);
            for (int p = 0; p <= i; p++) {
                attn[p] = expf(attn[p] - m);
                s += attn[p];
            }
            for (int p = 0; p <= i; p++)
                attn[p] /= s;
            for (int p = i + 1; p < t; p++)
                attn[p] = 0;
            attn += t;
        }
        cblas_sgemm(CblasRowMajor, CblasNoTrans, CblasNoTrans, t, D, t, 1, weights, t, v + j * D,
                    KV * D, 0, result + h * D, HN * D);
    }
}
static float mat[F * H], x[TOKENS * H], a[TOKENS * H], q[TOKENS * HN * D], k[TOKENS * H],
    v[TOKENS * H], z[TOKENS * HN * D], b[TOKENS * F], c[TOKENS * F];
int evaluate(int fd, Matrix *params, int rows, const int *tokens, int parts, const int *counts,
             int choices, const int *options, float *scores) {
    assert(rows >= 1 && rows <= TOKENS && parts > 0 && parts <= rows && choices > 0 &&
           choices <= 32);
    if (fd < 0)
        return -1;
    struct stat s;
    if (fstat(fd, &s) != 0 || s.st_size != 522640096) {
        return -1;
    }
    length = s.st_size;
    raw = mmap(NULL, length, PROT_READ, MAP_PRIVATE, fd, 0);
    if (raw == MAP_FAILED)
        return -1;
    for (int i = 0; i < rows; i++) {
        assert(tokens[i] >= 0 && tokens[i] < DICT);
        decode(params[0], tokens[i], 1, H, x + i * H);
    }
    for (int l = 0; l < N; l++) {
        Matrix *m = params + 3 + 11 * l;
        norm(x, m[0], rows, H, a);
        linear(a, m[1], rows, H, HN * D, q, mat);
        linear(a, m[2], rows, H, H, k, mat);
        linear(a, m[3], rows, H, H, v, mat);
        norm(q, m[4], rows * HN, D, q);
        norm(k, m[5], rows * KV, D, k);
        int n = 0;
        for (int p = 0; p < parts; p++) {
            int count = counts[p];
            assert(count >= 1 && n + count <= rows);
            attend(count, q + n * HN * D, k + n * H, v + n * H, z + n * HN * D, mat);
            n += count;
        }
        assert(n == rows);
        linear(z, m[6], rows, HN * D, H, a, mat);
        for (int j = 0; j < rows * H; j++)
            x[j] += a[j];
        norm(x, m[7], rows, H, a);
        linear(a, m[8], rows, H, F, b, mat);
        linear(a, m[9], rows, H, F, c, mat);
        for (int j = 0; j < rows * F; j++)
            b[j] = c[j] * b[j] / (1 + expf(-b[j]));
        linear(b, m[10], rows, F, H, a, mat);
        for (int j = 0; j < rows * H; j++)
            x[j] += a[j];
    }
    for (int j = 0; j < choices; j++) {
        assert(options[j] >= 0 && options[j] < DICT);
        decode(params[2], options[j], 1, H, mat + j * H);
    }
    int n = 0;
    for (int i = 0; i < parts; i++) {
        n += counts[i];
        norm(x + (n - 1) * H, params[1], 1, H, a);
        for (int j = 0; j < choices; j++) {
            scores[i * choices + j] = cblas_sdot(H, mat + j * H, 1, a, 1);
        }
    }
    munmap((void *)raw, length);
    return 0;
}

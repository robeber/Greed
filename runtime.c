/* Greed runtime: errors, printing, allocation, radix sort, test runner. */
#define _GNU_SOURCE
#define _CRT_SECURE_NO_WARNINGS
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#include <process.h>
#include <windows.h>
#else
#include <signal.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

void gr_bounds(int64_t line, int64_t i, int64_t n) {
    fflush(stdout);
    fprintf(stderr, "runtime error on line %lld: index %lld is outside an array of length %lld\n",
            (long long)line, (long long)i, (long long)n);
    exit(1);
}
void gr_fail(int64_t line, const char *why) {
    fflush(stdout);
    fprintf(stderr, "runtime error on line %lld: %s\n", (long long)line, why);
    exit(1);
}
/* Ask Linux for large pages on big arrays: far fewer page faults. */
static void huge(void *p, size_t bytes) {
#ifdef MADV_HUGEPAGE
    uintptr_t from = ((uintptr_t)p + 4095) & ~(uintptr_t)4095, to = ((uintptr_t)p + bytes) & ~(uintptr_t)4095;
    if (bytes >= (1u << 22)) madvise((void *)from, to - from, MADV_HUGEPAGE);
#else
    (void)p; (void)bytes;
#endif
}
void *gr_alloc(int64_t line, int64_t n, int64_t size) {
    if (n < 0) gr_fail(line, "array length is negative");
    if ((uint64_t)n > SIZE_MAX / (uint64_t)size) gr_fail(line, "array is too large");
    void *p = malloc(n ? (size_t)n * (size_t)size : 1);
    if (!p) gr_fail(line, "out of memory");
    huge(p, (size_t)n * (size_t)size);
    return p;
}
/* Greed code cannot touch memory it does not own, so a crash here means the stack ran out. */
#define OVERFLOW_MESSAGE "runtime error: stack overflow (recursion is too deep)\n"
#ifdef _WIN32
static LONG CALLBACK on_overflow(EXCEPTION_POINTERS *e) {
    if (e->ExceptionRecord->ExceptionCode != EXCEPTION_STACK_OVERFLOW) return EXCEPTION_CONTINUE_SEARCH;
    DWORD written;
    WriteFile(GetStdHandle(STD_ERROR_HANDLE), OVERFLOW_MESSAGE, sizeof OVERFLOW_MESSAGE - 1, &written, NULL);
    ExitProcess(1);
}
void gr_init(void) {
    ULONG spare = 1 << 16; /* stack kept back so the handler can run */
    _setmode(_fileno(stdout), _O_BINARY); /* print the same bytes on every system */
    SetThreadStackGuarantee(&spare);
    AddVectoredExceptionHandler(1, on_overflow);
}
int64_t gr_find(const uint8_t *a, int64_t n, const uint8_t *p, int64_t m, int64_t at) {
    if (m == 0) return at;
    while (n - at >= m) { /* Windows has no memmem */
        const uint8_t *hit = memchr(a + at, p[0], (size_t)(n - at - m + 1));
        if (!hit) break;
        if (!memcmp(hit, p, (size_t)m)) return hit - a;
        at = hit - a + 1;
    }
    return -1;
}
#else
static void on_segv(int sig) {
    (void)sig;
    if (write(2, OVERFLOW_MESSAGE, sizeof OVERFLOW_MESSAGE - 1) < 0) _exit(1);
    _exit(1);
}
void gr_init(void) {
    static char alt[1 << 16];
    stack_t st = {.ss_sp = alt, .ss_size = sizeof alt};
    struct sigaction sa = {.sa_handler = on_segv, .sa_flags = SA_ONSTACK};
    sigaltstack(&st, 0);
    sigaction(SIGSEGV, &sa, 0);
}
int64_t gr_find(const uint8_t *a, int64_t n, const uint8_t *p, int64_t m, int64_t at) {
    const uint8_t *hit = memmem(a + at, (size_t)(n - at), p, (size_t)m);
    return hit ? hit - a : -1;
}
#endif
int64_t gr_hash(const uint8_t *p, int64_t n) { /* FNV-1a, kept non-negative */
    uint64_t h = 1469598103934665603ULL;
    for (int64_t i = 0; i < n; i++) h = (h ^ p[i]) * 1099511628211ULL;
    return (int64_t)(h >> 1);
}
void gr_print_int(int64_t v) { printf("%lld", (long long)v); }
void gr_print_bool(int64_t v) { fputs(v ? "true" : "false", stdout); }
void gr_print_float(double v) { printf("%.15g", v); }
void gr_print_str(const char *s) { fputs(s, stdout); }
void gr_print_bytes(const char *s, int64_t n) { fwrite(s, 1, (size_t)n, stdout); }
void gr_print_space(void) { putchar(' '); }
void gr_print_newline(void) { putchar('\n'); }

/* Byte-wise radix sort. Keys are remapped so unsigned order equals numeric order. */
/* Sort a[0..n] on its low 'bits' bits, one byte per pass. The result ends up in a. */
static void lsd(uint64_t *a, uint64_t *tmp, int64_t n, int bits) {
    int passes = (bits + 10) / 11;
    size_t count[6][2048];
    uint64_t *src = a, *dst = tmp;
    memset(count, 0, (size_t)passes * sizeof count[0]);
    for (int64_t i = 0; i < n; i++)
        for (int b = 0; b < passes; b++) count[b][(a[i] >> (11 * b)) & 2047]++;
    for (int b = 0; b < passes; b++) {
        size_t at = 0;
        for (int k = 0; k < 2048; k++) { size_t c = count[b][k]; count[b][k] = at; at += c; }
        for (int64_t i = 0; i < n; i++) dst[count[b][(src[i] >> (11 * b)) & 2047]++] = src[i];
        uint64_t *s = src; src = dst; dst = s;
    }
    if (src != a) memcpy(a, src, (size_t)n * 8);
}
/* Big inputs are first split by their top byte, so each part fits in the CPU cache. */
static void msd(uint64_t *a, uint64_t *tmp, int64_t n, int bits) {
    if (n < 2 || bits <= 0) return;
    if (n < (1 << 18) || bits <= 11) { lsd(a, tmp, n, bits); return; }
    int shift = bits - 11;
    size_t end[2048] = {0}, at = 0;
    for (int64_t i = 0; i < n; i++) end[(a[i] >> shift) & 2047]++;
    for (int k = 0; k < 2048; k++) { size_t c = end[k]; end[k] = at; at += c; }
    for (int64_t i = 0; i < n; i++) tmp[end[(a[i] >> shift) & 2047]++] = a[i];
    for (size_t k = 0, from = 0; k < 2048; from = end[k++]) {
        size_t c = end[k] - from;
        msd(tmp + from, a + from, (int64_t)c, shift);
        memcpy(a + from, tmp + from, c * 8);
    }
}
static void radix(uint64_t *a, int64_t n) {
    if (n < 2) return;
    uint64_t differ = 0;
    for (int64_t i = 1; i < n; i++) differ |= a[i] ^ a[0];
    if (!differ) return;
    uint64_t *tmp = gr_alloc(0, n, 8);
    msd(a, tmp, n, 64 - __builtin_clzll(differ));
    free(tmp);
}
void gr_sort_int(uint64_t *a, int64_t n) {
    for (int64_t i = 0; i < n; i++) a[i] ^= 1ULL << 63;
    radix(a, n);
    for (int64_t i = 0; i < n; i++) a[i] ^= 1ULL << 63;
}
void gr_sort_float(void *p, int64_t n) {
    uint64_t *a = p, x;
    for (int64_t i = 0; i < n; i++) {
        memcpy(&x, (char *)p + 8 * i, 8);
        x = (x >> 63) ? ~x : x | (1ULL << 63);
        memcpy((char *)p + 8 * i, &x, 8);
    }
    radix(a, n);
    for (int64_t i = 0; i < n; i++) {
        memcpy(&x, (char *)p + 8 * i, 8);
        x = (x >> 63) ? x & ~(1ULL << 63) : ~x;
        memcpy((char *)p + 8 * i, &x, 8);
    }
}

static int passed, failed;
static void report(int ok, const char *name) {
    ok ? passed++ : failed++;
    printf("%s %s\n", ok ? "ok   " : "FAIL ", name);
}
/* Each test gets its own process, so one failure does not stop the rest. */
#ifdef _WIN32
void gr_test(void (*test)(void), const char *name) {
    static int next;
    int mine = next++;
    const char *only = getenv("GREED_TEST_ONLY");
    if (only) { /* we are the child: run just the requested test */
        if (atoi(only) == mine) { test(); fflush(stdout); exit(0); }
        return;
    }
    char number[16], self[MAX_PATH];
    snprintf(number, sizeof number, "%d", mine);
    GetModuleFileNameA(NULL, self, MAX_PATH);
    fflush(stdout);
    _putenv_s("GREED_TEST_ONLY", number);
    intptr_t code = _spawnl(_P_WAIT, self, "greed-test", (char *)NULL);
    _putenv_s("GREED_TEST_ONLY", "");
    report(code == 0, name);
}
#else
void gr_test(void (*test)(void), const char *name) {
    fflush(stdout);
    pid_t pid = fork();
    if (pid == 0) { test(); fflush(stdout); _exit(0); }
    int status = 0;
    report(pid > 0 && waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status), name);
}
#endif
int gr_test_summary(void) {
    printf("%d passed, %d failed\n", passed, failed);
    return failed != 0;
}

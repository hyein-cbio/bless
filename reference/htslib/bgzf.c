// Comparison reader: FILE [VIRTUAL_OFFSET [COUNT]], decoded bytes on stdout.
#include <errno.h>
#include <htslib/bgzf.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static uint64_t number(const char *s) {
    char *end;
    errno = 0;
    unsigned long long value = strtoull(s, &end, 10);
    if (errno || *s < '0' || *s > '9' || *end) {
        fprintf(stderr, "expected an unsigned decimal integer: %s\n", s);
        exit(2);
    }
    return value;
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 4) {
        fprintf(stderr, "usage: %s FILE [VIRTUAL_OFFSET [COUNT]]\n", argv[0]);
        return 2;
    }
    uint64_t pos = argc > 2 ? number(argv[2]) : 0;
    uint64_t left = argc > 3 ? number(argv[3]) : UINT64_MAX;
    BGZF *fp = bgzf_open(argv[1], "r");
    if (!fp) return 1;
    int status = 1;
    if (bgzf_compression(fp) != 2 || pos > INT64_MAX ||
        (pos && bgzf_seek(fp, (int64_t)pos, SEEK_SET) < 0)) goto done;
    unsigned char buf[65536];
    while (left) {
        ssize_t n = bgzf_read(fp, buf, left < sizeof buf ? left : sizeof buf);
        if (n < 0) goto done;
        if (!n) break;
        if (fwrite(buf, 1, (size_t)n, stdout) != (size_t)n) goto done;
        left -= (uint64_t)n;
    }
    status = fflush(stdout) != 0;
done:
    if (bgzf_close(fp) < 0) status = 1;
    if (status) fprintf(stderr, "BGZF read or write failed\n");
    return status;
}

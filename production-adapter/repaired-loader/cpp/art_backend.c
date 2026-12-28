#define _GNU_SOURCE 1
#include "art_backend.h"
#include "guard_gate.h"
#ifdef __ANDROID__
#include <android/log.h>
#endif
#if !defined(__aarch64__) && !defined(__x86_64__)
#error Unsupported 64-bit architecture for dynamic ART backend
#endif
#include <elf.h>
#include <link.h>
#include <dlfcn.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <stdatomic.h>
#include <sys/uio.h>
#include <sys/syscall.h>
#include <sys/prctl.h>
#include <fcntl.h>
#include <errno.h>
#include <unistd.h>

#ifdef __ANDROID__
_Static_assert(sizeof(struct JNINativeInterface) == 233 * sizeof(void *), "Android JNI table ABI");
#else
_Static_assert(sizeof(struct JNINativeInterface) >= 233 * sizeof(void *), "Host JNI table ABI");
#endif

static const char SYM_SET_OVERRIDE[] = "_ZN3art9JNIEnvExt16SetTableOverrideEPK18JNINativeInterface";
static const char SYM_GET_TABLE[]    = "_ZN3art9JNIEnvExt16GetFunctionTableEb";

struct Image {
    uintptr_t base;
    Elf64_Phdr ph[64];
    size_t count;
    unsigned seen;
};

struct DynInfo {
    uintptr_t symtab;
    uintptr_t strtab;
    size_t strsz;
    size_t syment;
    uintptr_t gnu_hash;
    uintptr_t sysv_hash;
    int has_term;
};

#ifndef ART_BACKEND_HOST_TEST
static int read_mem_pipe(uintptr_t p, void *out, size_t n) {
    int fds[2];
    if (pipe2(fds, O_CLOEXEC | O_NONBLOCK) != 0) return 0;
    size_t done = 0;
    int ok = 1;
    while (done < n) {
        size_t chunk = n - done;
        if (chunk > 4096) chunk = 4096;
        ssize_t w = write(fds[1], (const unsigned char *)p + done, chunk);
        if (w <= 0) { ok = 0; break; }
        size_t got = 0;
        while (got < (size_t)w) {
            ssize_t r = read(fds[0], (unsigned char *)out + done + got, (size_t)w - got);
            if (r <= 0) { ok = 0; break; }
            got += (size_t)r;
        }
        if (!ok) break;
        done += (size_t)w;
    }
    close(fds[0]);
    close(fds[1]);
    return ok && done == n;
}

static int read_mem(uintptr_t p, void *out, size_t n) {
#if defined(__aarch64__)
    if (p >> 56) {
        long ctrl = prctl(PR_GET_TAGGED_ADDR_CTRL, 0, 0, 0, 0);
        if (ctrl < 0 || !(ctrl & 1)) return 0;
        p &= UINT64_C(0x00ffffffffffffff);
    }
#endif
    if (!p || n > UINTPTR_MAX - p || (p >> 48)) return 0;
    struct iovec local = { out, n }, remote = { (void *)p, n };
    errno = 0;
    /* All arguments MUST be 64-bit long for variadic syscall(); on x86_64 the 7th arg (flags)
     * is passed on the stack, where a 32-bit int literal leaves upper 32 bits uninitialized -> EINVAL. */
    ssize_t got = syscall((long)SYS_process_vm_readv, (long)getpid(),
                          (long)&local, 1L, (long)&remote, 1L, 0L);
    if (got == (ssize_t)n) return 1;
    if (got < 0 && (errno == ENOSYS || errno == EPERM || errno == EACCES))
        return read_mem_pipe(p, out, n);
    return 0;
}
#else
static int host_test_read_mem(uintptr_t p, void *out, size_t n);
static int read_mem(uintptr_t p, void *out, size_t n) { return host_test_read_mem(p, out, n); }
static int host_test_dladdr(const void *addr, Dl_info *di);
static int host_test_find_image(JNIEnv *env, struct Image *im);
#endif

static int read_cstr(uintptr_t p, char *out, size_t cap) {
    if (!p || cap < 2) return 0;
    size_t off = 0;
    while (off + 1 < cap) {
        size_t to_page = 4096u - (size_t)((p + off) & 4095u);
        size_t chunk = cap - 1 - off;
        if (chunk > to_page) chunk = to_page;
        if (!read_mem(p + off, out + off, chunk)) return 0;
        if (memchr(out + off, 0, chunk) != NULL) return 1;
        off += chunk;
    }
    out[cap - 1] = 0;
    return 1;
}

static int range(const struct Image *im, uintptr_t p, size_t n, unsigned flags) {
    if (!p || n > UINTPTR_MAX - p) return 0;
    for (size_t j = 0; j < im->count; j++) {
        const Elf64_Phdr *h = &im->ph[j];
        if (h->p_type != PT_LOAD || (h->p_flags & flags) != flags || h->p_vaddr > UINTPTR_MAX - im->base) continue;
        uintptr_t lo = im->base + h->p_vaddr;
        if (h->p_memsz > UINTPTR_MAX - lo) continue;
        if (p >= lo && p + n <= lo + h->p_memsz) return 1;
    }
    return 0;
}

static int art_path_match(const char *p) {
    if (!p) return 0;
    if (!strcmp(p, "/apex/com.android.art/lib64/libart.so")) return 1;
    if (!strcmp(p, "/system/lib64/libart.so")) return 1;
    /* Match versioned or variant APEX paths:
     * /apex/com.android.art@<ver>/lib64/libart.so
     * /apex/com.android.art.<variant>/lib64/libart.so */
    const char prefix[] = "/apex/com.android.art";
    const char suffix[] = "/lib64/libart.so";
    size_t plen = strlen(p), pre = sizeof(prefix) - 1, suf = sizeof(suffix) - 1;
    if (plen <= pre + suf || memcmp(p, prefix, pre) != 0 || memcmp(p + plen - suf, suffix, suf) != 0) return 0;
    if (p[pre] != '@' && p[pre] != '.') return 0;
    for (size_t k = pre; k < plen - suf; k++) {
        if (p[k] == '/') return 0;
    }
    return 1;
}

#ifndef ART_BACKEND_HOST_TEST
static int image_cb(struct dl_phdr_info *info, size_t size, void *arg) {
    struct Image *im = (struct Image *)arg;
    struct dl_phdr_info i = {0};
    char name[160] = {0};
    size_t need = offsetof(struct dl_phdr_info, dlpi_phnum) + sizeof(i.dlpi_phnum);
    if (size < need || !read_mem((uintptr_t)info, &i, need) || !i.dlpi_name) return 0;
    if (!read_cstr((uintptr_t)i.dlpi_name, name, sizeof(name)) || !art_path_match(name)) return 0;
    im->seen++;
    im->base = i.dlpi_addr;
    im->count = 0;
    if (i.dlpi_phnum && i.dlpi_phnum <= 64 &&
        read_mem((uintptr_t)i.dlpi_phdr, im->ph, i.dlpi_phnum * sizeof(im->ph[0]))) {
        im->count = i.dlpi_phnum;
    }
    return 0;
}

static int resolve_image_from_env(JNIEnv *env, struct Image *im) {
    uintptr_t table = 0;
    if (!read_mem((uintptr_t)env, &table, sizeof(table)) || !table) return 0;
    Dl_info di = {0};
    if (!dladdr((void *)table, &di) || !di.dli_fbase || !di.dli_fname) return 0;
    char name[160] = {0};
    if (!read_cstr((uintptr_t)di.dli_fname, name, sizeof(name)) || !art_path_match(name)) return 0;
    uintptr_t base = (uintptr_t)di.dli_fbase;
    Elf64_Ehdr eh = {0};
    if (!read_mem(base, &eh, sizeof(eh))) return 0;
    if (memcmp(eh.e_ident, ELFMAG, SELFMAG) != 0 || eh.e_ident[EI_CLASS] != ELFCLASS64 ||
        eh.e_phentsize != sizeof(Elf64_Phdr) || eh.e_phnum == 0 || eh.e_phnum > 64 ||
        eh.e_phoff > UINTPTR_MAX - base) return 0;
    if (!read_mem(base + eh.e_phoff, im->ph, (size_t)eh.e_phnum * sizeof(Elf64_Phdr))) return 0;
    im->base = base;
    im->count = eh.e_phnum;
    im->seen = 1;
    return 1;
}
#endif

static uintptr_t dynptr(const struct Image *im, uintptr_t p, size_t n) {
    if (!p) return 0;
    if (range(im, p, n, PF_R)) return p;
    return p <= UINTPTR_MAX - im->base && range(im, im->base + p, n, PF_R) ? im->base + p : 0;
}

static int extract_build_id(const struct Image *im, uintptr_t addr, size_t len, char out_hex[65]) {
    if (len > 65536 || !range(im, addr, len, PF_R)) return 0;
    size_t at = 0;
    while (len - at >= sizeof(Elf64_Nhdr)) {
        Elf64_Nhdr h;
        if (!read_mem(addr + at, &h, sizeof(h))) return 0;
        at += sizeof(h);
        size_t ns = ((size_t)h.n_namesz + 3u) & ~(size_t)3u;
        size_t ds = ((size_t)h.n_descsz + 3u) & ~(size_t)3u;
        if (ns > len - at || ds > len - at - ns) return 0;
        if (h.n_type == NT_GNU_BUILD_ID && h.n_namesz == 4 &&
            h.n_descsz >= 8 && h.n_descsz <= 32) {
            char name[4];
            unsigned char id[32];
            if (read_mem(addr + at, name, sizeof(name)) && memcmp(name, "GNU", 4) == 0 &&
                read_mem(addr + at + ns, id, h.n_descsz)) {
                static const char hex[] = "0123456789abcdef";
                for (size_t k = 0; k < h.n_descsz; k++) {
                    out_hex[k * 2]     = hex[id[k] >> 4];
                    out_hex[k * 2 + 1] = hex[id[k] & 0x0fu];
                }
                out_hex[h.n_descsz * 2] = '\0';
                return 1;
            }
            return 0;
        }
        at += ns + ds;
    }
    return 0;
}

static uint32_t elf_gnu_hash(const char *s) {
    uint32_t h = 5381u;
    for (const unsigned char *p = (const unsigned char *)s; *p; ++p)
        h = (h << 5) + h + *p;
    return h;
}

static uint32_t elf_sysv_hash(const char *s) {
    uint32_t h = 0u, g;
    for (const unsigned char *p = (const unsigned char *)s; *p; ++p) {
        h = (h << 4) + *p;
        g = h & 0xf0000000u;
        if (g) h ^= g >> 24;
        h &= ~g;
    }
    return h;
}

static int parse_dynamic(const struct Image *im, struct DynInfo *dyn, char build_id_hex[65]) {
    memset(dyn, 0, sizeof(*dyn));
    strcpy(build_id_hex, "none");
    for (size_t j = 0; j < im->count; j++) {
        const Elf64_Phdr *h = &im->ph[j];
        if (h->p_vaddr > UINTPTR_MAX - im->base) return 0;
        uintptr_t a = im->base + h->p_vaddr;
        if (h->p_type == PT_NOTE && strcmp(build_id_hex, "none") == 0) {
            (void)extract_build_id(im, a, h->p_memsz, build_id_hex);
        }
        if (h->p_type != PT_DYNAMIC) continue;
        if (h->p_memsz > 65536 || !range(im, a, h->p_memsz, PF_R)) return 0;
        for (size_t k = 0; k < h->p_memsz / sizeof(Elf64_Dyn); k++) {
            Elf64_Dyn d;
            if (!read_mem(a + k * sizeof(d), &d, sizeof(d))) return 0;
            if (d.d_tag == DT_NULL) { dyn->has_term = 1; break; }
            if (d.d_tag == DT_SYMTAB)   dyn->symtab = (uintptr_t)d.d_un.d_ptr;
            if (d.d_tag == DT_STRTAB)   dyn->strtab = (uintptr_t)d.d_un.d_ptr;
            if (d.d_tag == DT_STRSZ)    dyn->strsz = (size_t)d.d_un.d_val;
            if (d.d_tag == DT_SYMENT)   dyn->syment = (size_t)d.d_un.d_val;
            if (d.d_tag == DT_GNU_HASH) dyn->gnu_hash = (uintptr_t)d.d_un.d_ptr;
            if (d.d_tag == DT_HASH)     dyn->sysv_hash = (uintptr_t)d.d_un.d_ptr;
        }
    }
    if (!dyn->has_term || dyn->syment != sizeof(Elf64_Sym) ||
        !dyn->strsz || dyn->strsz > 64u * 1024u * 1024u) {
        return 0;
    }
    dyn->symtab = dynptr(im, dyn->symtab, sizeof(Elf64_Sym));
    dyn->strtab = dynptr(im, dyn->strtab, dyn->strsz);
    if (!dyn->symtab || !dyn->strtab) return 0;
    if (dyn->gnu_hash)  dyn->gnu_hash  = dynptr(im, dyn->gnu_hash, 16);
    if (dyn->sysv_hash) dyn->sysv_hash = dynptr(im, dyn->sysv_hash, 8);
    return (dyn->gnu_hash != 0 || dyn->sysv_hash != 0);
}

static int check_sym_match(const struct Image *im, const struct DynInfo *dyn,
                           uint32_t sym_idx, const char *target_name, size_t target_len,
                           Elf64_Sym *sym_out) {
    if (sym_idx > (1u << 22)) return 0;
    size_t sym_off = (size_t)sym_idx * sizeof(Elf64_Sym);
    if (sym_off > UINTPTR_MAX - dyn->symtab) return 0;
    uintptr_t sp = dyn->symtab + sym_off;
    Elf64_Sym sym = {0};
    if (!range(im, sp, sizeof(sym), PF_R) || !read_mem(sp, &sym, sizeof(sym))) return 0;
    if (sym.st_name >= dyn->strsz || target_len + 1 > dyn->strsz - sym.st_name) return 0;
    if (target_len + 1 > 96) return 0;
    char buf[96] = {0};
    uintptr_t np = dyn->strtab + sym.st_name;
    if (!range(im, np, target_len + 1, PF_R) || !read_mem(np, buf, target_len + 1)) return 0;
    if (memcmp(buf, target_name, target_len + 1) != 0) return 0;
    unsigned char bind = ELF64_ST_BIND(sym.st_info);
    unsigned char type = ELF64_ST_TYPE(sym.st_info);
    if (type != STT_FUNC || (bind != STB_GLOBAL && bind != STB_WEAK) || sym.st_shndx == SHN_UNDEF) return 0;
    *sym_out = sym;
    return 1;
}

static int lookup_gnu_hash(const struct Image *im, const struct DynInfo *dyn,
                           const char *name, size_t nlen, Elf64_Sym *sym_out) {
    if (!dyn->gnu_hash) return 0;
    uint32_t hdr[4] = {0};
    if (!read_mem(dyn->gnu_hash, hdr, sizeof(hdr))) return 0;
    uint32_t nbuckets = hdr[0], symoffset = hdr[1], bloom_size = hdr[2], bloom_shift = hdr[3];
    if (nbuckets == 0 || nbuckets > (1u << 20) ||
        bloom_size == 0 || (bloom_size & (bloom_size - 1u)) != 0 || bloom_size > (1u << 20) ||
        bloom_shift >= 64u) {
        return 0;
    }
    uintptr_t bloom_addr = dyn->gnu_hash + 16u;
    size_t bloom_bytes = (size_t)bloom_size * sizeof(uint64_t);
    size_t bucket_bytes = (size_t)nbuckets * sizeof(uint32_t);
    if (!range(im, bloom_addr, bloom_bytes, PF_R)) return 0;
    uintptr_t bucket_addr = bloom_addr + bloom_bytes;
    if (!range(im, bucket_addr, bucket_bytes, PF_R)) return 0;
    uintptr_t chain_addr = bucket_addr + bucket_bytes;

    uint32_t h = elf_gnu_hash(name);
    size_t word_idx = (size_t)((h / 64u) & (bloom_size - 1u));
    uint64_t bloom_word = 0;
    if (!read_mem(bloom_addr + word_idx * sizeof(uint64_t), &bloom_word, sizeof(bloom_word))) return 0;
    uint64_t mask = (UINT64_C(1) << (h & 63u)) | (UINT64_C(1) << ((h >> bloom_shift) & 63u));
    if ((bloom_word & mask) != mask) return 0;

    uint32_t sym_idx = 0;
    if (!read_mem(bucket_addr + (size_t)(h % nbuckets) * sizeof(uint32_t), &sym_idx, sizeof(sym_idx))) return 0;
    if (sym_idx < symoffset) return 0;

    for (size_t steps = 0; steps < 4096u; ++steps, ++sym_idx) {
        size_t ch_off = (size_t)(sym_idx - symoffset) * sizeof(uint32_t);
        if (ch_off > UINTPTR_MAX - chain_addr) return 0;
        uintptr_t ch_p = chain_addr + ch_off;
        uint32_t ch = 0;
        if (!range(im, ch_p, sizeof(ch), PF_R) || !read_mem(ch_p, &ch, sizeof(ch))) return 0;
        if (((ch ^ h) & ~1u) == 0) {
            if (check_sym_match(im, dyn, sym_idx, name, nlen, sym_out)) return 1;
        }
        if (ch & 1u) break;
    }
    return 0;
}

static int lookup_sysv_hash(const struct Image *im, const struct DynInfo *dyn,
                            const char *name, size_t nlen, Elf64_Sym *sym_out) {
    if (!dyn->sysv_hash) return 0;
    uint32_t hdr[2] = {0};
    if (!read_mem(dyn->sysv_hash, hdr, sizeof(hdr))) return 0;
    uint32_t nbucket = hdr[0], nchain = hdr[1];
    if (nbucket == 0 || nbucket > (1u << 20) || nchain == 0 || nchain > (1u << 20)) return 0;
    uintptr_t bucket_addr = dyn->sysv_hash + 8u;
    size_t bucket_bytes = (size_t)nbucket * sizeof(uint32_t);
    size_t chain_bytes = (size_t)nchain * sizeof(uint32_t);
    if (!range(im, bucket_addr, bucket_bytes, PF_R)) return 0;
    uintptr_t chain_addr = bucket_addr + bucket_bytes;
    if (!range(im, chain_addr, chain_bytes, PF_R)) return 0;

    uint32_t h = elf_sysv_hash(name);
    uint32_t sym_idx = 0;
    if (!read_mem(bucket_addr + (size_t)(h % nbucket) * sizeof(uint32_t), &sym_idx, sizeof(sym_idx))) return 0;

    size_t max_steps = nchain < 4096u ? nchain : 4096u;
    for (size_t steps = 0; steps < max_steps && sym_idx != 0 && sym_idx < nchain; ++steps) {
        if (check_sym_match(im, dyn, sym_idx, name, nlen, sym_out)) return 1;
        if (!read_mem(chain_addr + (size_t)sym_idx * sizeof(uint32_t), &sym_idx, sizeof(sym_idx))) return 0;
    }
    return 0;
}

static int resolve_exported_func(const struct Image *im, const struct DynInfo *dyn,
                                 const char *sym_name, uintptr_t *fn_out) {
    size_t nlen = strlen(sym_name);
    Elf64_Sym sym = {0};
    int found = lookup_gnu_hash(im, dyn, sym_name, nlen, &sym);
    if (!found) found = lookup_sysv_hash(im, dyn, sym_name, nlen, &sym);
    if (!found || !sym.st_value || sym.st_value > UINTPTR_MAX - im->base) return 0;
    uintptr_t fn = im->base + sym.st_value;
    size_t check_sz = (sym.st_size >= 4u && sym.st_size <= 4096u) ? (size_t)sym.st_size : 4u;
    if (!range(im, fn, check_sz, PF_R | PF_X)) return 0;
    Dl_info di = {0};
#ifndef ART_BACKEND_HOST_TEST
    if (!dladdr((void *)fn, &di)) return 0;
#else
    if (!host_test_dladdr((void *)fn, &di)) return 0;
#endif
    char dname[96] = {0};
    if ((uintptr_t)di.dli_fbase != im->base || (uintptr_t)di.dli_saddr != fn ||
        !di.dli_sname || nlen + 1 > sizeof(dname) ||
        !read_mem((uintptr_t)di.dli_sname, dname, nlen + 1) ||
        memcmp(dname, sym_name, nlen + 1) != 0) {
        return 0;
    }
    *fn_out = fn;
    return 1;
}

static uintptr_t pre_observed_table;
void art_backend_observe_pre(JNIEnv *env) {
    pre_observed_table = 0;
    if (env) (void)read_mem((uintptr_t)env, &pre_observed_table, sizeof(pre_observed_table));
}

static int resolve_impl(JNIEnv *env, struct ArtBackend *out, const char **stage_out, char build_id_hex[65]) {
    strcpy(build_id_hex, "none");
    *stage_out = "DL_ITERATE_PHDR";
    struct Image im = {0};
#ifndef ART_BACKEND_HOST_TEST
    dl_iterate_phdr(image_cb, &im);
    if (im.seen != 1) {
        memset(&im, 0, sizeof(im));
        (void)resolve_image_from_env(env, &im);
    }
#else
    (void)host_test_find_image(env, &im);
#endif
    if (im.seen != 1 || !im.count) return 1;

    *stage_out = "PHDR_DYNAMIC";
    struct DynInfo dyn = {0};
    if (!parse_dynamic(&im, &dyn, build_id_hex)) return 1;

    *stage_out = "RESOLVE_SET_OVERRIDE";
    uintptr_t fn_set = 0, fn_get = 0;
    if (!resolve_exported_func(&im, &dyn, SYM_SET_OVERRIDE, &fn_set)) return 1;

    *stage_out = "RESOLVE_GET_FUNCTION_TABLE";
    if (!resolve_exported_func(&im, &dyn, SYM_GET_TABLE, &fn_get)) return 1;

    *stage_out = "ENV_TABLE_RANGE";
    uintptr_t env_table = 0;
    if (!read_mem((uintptr_t)env, &env_table, sizeof(env_table)) ||
        !range(&im, env_table, sizeof(struct JNINativeInterface), PF_R)) {
        return 1;
    }

    /* Call pure read-only art::JNIEnvExt::GetFunctionTable(bool):
     *   if (table_override_ != nullptr) return table_override_;
     *   return check_jni ? GetCheckJniNativeInterface() : GetJniNativeInterface();
     * Therefore plain_tbl != check_tbl mathematically proves table_override_ == NULL,
     * and env_table == plain_tbl mathematically proves PLAIN_ART_JNI (CheckJNI rejected). */
    *stage_out = "OVERRIDE_ZERO_CHECK";
    const struct JNINativeInterface *(*get_table_fn)(bool) =
        (const struct JNINativeInterface *(*)(bool))fn_get;
    const struct JNINativeInterface *plain_tbl = get_table_fn(false);
    const struct JNINativeInterface *check_tbl = get_table_fn(true);
    if (!plain_tbl || !check_tbl || plain_tbl == check_tbl) return 1;

    *stage_out = "TABLES_IN_ART_IMAGE";
    if (!range(&im, (uintptr_t)plain_tbl, sizeof(struct JNINativeInterface), PF_R) ||
        !range(&im, (uintptr_t)check_tbl, sizeof(struct JNINativeInterface), PF_R)) {
        return 1;
    }

    *stage_out = "PLAIN_ART_JNI_MATCH";
    if (env_table != (uintptr_t)plain_tbl) return 1;

    *stage_out = "PLAIN_ART_JNI_SLOTS";
    struct JNINativeInterface plain_copy = {0}, check_copy = {0};
    if (!read_mem((uintptr_t)plain_tbl, &plain_copy, sizeof(plain_copy)) ||
        !read_mem((uintptr_t)check_tbl, &check_copy, sizeof(check_copy))) {
        return 1;
    }
    const uintptr_t required_exec_slots[] = {
        (uintptr_t)plain_copy.GetVersion,
        (uintptr_t)plain_copy.FindClass,
        (uintptr_t)plain_copy.CallBooleanMethod,
        (uintptr_t)plain_copy.CallBooleanMethodV,
        (uintptr_t)plain_copy.CallBooleanMethodA,
        (uintptr_t)plain_copy.CallStaticIntMethod,
        (uintptr_t)plain_copy.RegisterNatives,
        (uintptr_t)plain_copy.GetObjectRefType,
        (uintptr_t)plain_copy.IsSameObject,
        (uintptr_t)plain_copy.NewLocalRef,
        (uintptr_t)plain_copy.DeleteLocalRef,
        (uintptr_t)plain_copy.NewGlobalRef,
        (uintptr_t)plain_copy.DeleteGlobalRef,
        (uintptr_t)plain_copy.IsInstanceOf,
        (uintptr_t)plain_copy.ExceptionCheck,
        (uintptr_t)plain_copy.GetLongField,
    };
    for (size_t j = 0; j < sizeof(required_exec_slots) / sizeof(required_exec_slots[0]); j++) {
        if (!range(&im, required_exec_slots[j], 4, PF_R | PF_X)) return 1;
    }
    if (plain_copy.GetVersion == check_copy.GetVersion ||
        plain_copy.FindClass == check_copy.FindClass ||
        plain_copy.CallBooleanMethodA == check_copy.CallBooleanMethodA ||
        plain_copy.RegisterNatives == check_copy.RegisterNatives ||
        plain_copy.GetObjectRefType == check_copy.GetObjectRefType) {
        return 1;
    }

    out->original = plain_tbl;
    out->get_table = get_table_fn;
    out->set_override = (void (*)(const struct JNINativeInterface *))fn_set;
    *stage_out = "OK";
    return 0;
}

int art_backend_resolve(JNIEnv *env, struct ArtBackend *out) {
    const char *stage = "GUARD_POST";
    char build_id_hex[65] = "none";
    uint64_t start = guard_now_ns();
    int rc = guard_gate_post() ? resolve_impl(env, out, &stage, build_id_hex) : 1;
    uint64_t end = guard_now_ns();
    uintptr_t post_table = rc == 0 ? (uintptr_t)out->original : 0;
    int switched = (pre_observed_table != 0 && post_table != 0 && pre_observed_table != post_table);
#ifdef __ANDROID__
    __android_log_print(rc ? ANDROID_LOG_WARN : ANDROID_LOG_INFO, INTENT_BUILD_TAG,
        "art_gate accepted=%d stage=%s mode=DYNAMIC_SDK32_36 build_id=%s gate_ns=%llu required=PLAIN_ART_JNI_AND_ZERO_OVERRIDE pre_table=0x%llx post_table=0x%llx pre_post_table_switched=%d published=0",
        rc == 0, stage, build_id_hex, (unsigned long long)(end >= start ? end - start : 0),
        (unsigned long long)pre_observed_table, (unsigned long long)post_table, switched);
#else
    (void)start; (void)end; (void)switched; (void)post_table;
#endif
    return rc;
}

int art_backend_publish(JNIEnv *env, const struct ArtBackend *art, const struct JNINativeInterface *table) {
    /* Mandatory at the final write site: cannot invoke publication with only ART approval. */
    if (!guard_gate_post()) {
#ifdef __ANDROID__
        __android_log_print(ANDROID_LOG_WARN, INTENT_BUILD_TAG, "SAFE guard_final_rejected published=0");
#endif
        return 1;
    }
    if (!art || !art->original || !art->get_table || !art->set_override) return 1;
    uintptr_t current = 0;
    const struct JNINativeInterface *plain_now = art->get_table(false);
    const struct JNINativeInterface *check_now = art->get_table(true);
    if (plain_now != art->original || !check_now || check_now == art->original ||
        !read_mem((uintptr_t)env, &current, sizeof(current)) || current != (uintptr_t)art->original) {
        return 1;
    }
    atomic_thread_fence(memory_order_release);
    /* Static void(const JNINativeInterface*), no this argument. ART itself takes
     * thread_list_lock_ then jni_function_table_lock_ and resets thread tables.
     * Never try to hold/reconstruct these private locks in the module. */
    uint64_t start = guard_now_ns();
    art->set_override(table);
    uint64_t end = guard_now_ns();
#ifdef __ANDROID__
    __android_log_print(ANDROID_LOG_INFO, INTENT_BUILD_TAG,
        "art_publish returned=1 mode=DYNAMIC_SDK32_36 set_table_ns=%llu guard_scope=%s",
        (unsigned long long)(end >= start ? end - start : 0), INTENT_GUARD_SCOPE);
#else
    (void)start; (void)end;
#endif
    return 0;
}

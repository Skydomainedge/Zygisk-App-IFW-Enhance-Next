/* Host unit tests for universal SDK 32-36 dynamic ART backend (art_backend.c).
 * Validates both real Android libart.so ELF64 binaries (DT_GNU_HASH + PT_NOTE)
 * and full synthetic resolve/publish positive & negative security gates. */
#define ART_BACKEND_HOST_TEST 1
#define _GNU_SOURCE 1
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static int mock_guard_post = 1;
int guard_gate_post(void) { return mock_guard_post; }
uint64_t guard_now_ns(void) { return 1000000000ull; }

#include "cpp/art_backend.c"

/* ---------- Mock memory & dladdr for synthetic resolve/publish tests ---------- */
static uintptr_t mock_mem_lo = 0, mock_mem_hi = 0;
static struct Image mock_im;
static uintptr_t mock_fn_set = 0, mock_fn_get = 0;

static int host_test_read_mem(uintptr_t p, void *out, size_t n) {
    if (!p || n > UINTPTR_MAX - p) return 0;
    /* Allow reading stack/globals inside test process as well as mapped ELF buffers */
    if (mock_mem_lo && p >= mock_mem_lo && p + n <= mock_mem_hi) {
        memcpy(out, (const void *)p, n);
        return 1;
    }
    memcpy(out, (const void *)p, n);
    return 1;
}

static int host_test_dladdr(const void *addr, Dl_info *di) {
    memset(di, 0, sizeof(*di));
    uintptr_t a = (uintptr_t)addr;
    if (a == mock_fn_set) {
        di->dli_fbase = (void *)mock_im.base;
        di->dli_saddr = (void *)mock_fn_set;
        di->dli_sname = SYM_SET_OVERRIDE;
        return 1;
    }
    if (a == mock_fn_get) {
        di->dli_fbase = (void *)mock_im.base;
        di->dli_saddr = (void *)mock_fn_get;
        di->dli_sname = SYM_GET_TABLE;
        return 1;
    }
    return 0;
}

static int host_test_find_image(JNIEnv *env, struct Image *im) {
    (void)env;
    *im = mock_im;
    return im->seen == 1;
}

/* Mock ART runtime state */
static struct JNINativeInterface_ mock_plain_tbl;
static struct JNINativeInterface_ mock_check_tbl;
static const struct JNINativeInterface_ *mock_table_override = NULL;
static int mock_set_override_calls = 0;

static const struct JNINativeInterface_ *mock_art_get_table(bool check_jni) {
    if (mock_table_override != NULL) return mock_table_override;
    return check_jni ? &mock_check_tbl : &mock_plain_tbl;
}

static void mock_art_set_override(const struct JNINativeInterface_ *tbl) {
    mock_table_override = tbl;
    mock_set_override_calls++;
}

static void dummy_plain_fn(void) {}
static void dummy_check_fn(void) {}

/* Build a minimal in-memory ELF64 dynamic section + hash table (GNU or SYSV) */
static void test_synthetic_resolve_and_publish(int use_gnu_hash) {
    static unsigned char img[16384];
    memset(img, 0, sizeof(img));
    uintptr_t base = (uintptr_t)img;

    /* Put string table at +0x100 */
    char *strtab = (char *)(img + 0x100);
    size_t str_pos = 1;
    size_t off_set = str_pos;
    memcpy(strtab + str_pos, SYM_SET_OVERRIDE, sizeof(SYM_SET_OVERRIDE));
    str_pos += sizeof(SYM_SET_OVERRIDE);
    size_t off_get = str_pos;
    memcpy(strtab + str_pos, SYM_GET_TABLE, sizeof(SYM_GET_TABLE));
    str_pos += sizeof(SYM_GET_TABLE);

    /* Put symtab at +0x400: index 0 = undef, index 1 = SetTableOverride, index 2 = GetFunctionTable */
    Elf64_Sym *syms = (Elf64_Sym *)(img + 0x400);
    /* Wait: st_value must point to real callable functions inside executable segment of mock_im! */
    uintptr_t f_set = (uintptr_t)&mock_art_set_override;
    uintptr_t f_get = (uintptr_t)&mock_art_get_table;
    uintptr_t f_plain = (uintptr_t)&dummy_plain_fn;
    uintptr_t f_check = (uintptr_t)&dummy_check_fn;

    /* Find min/max covering img, mock tables, and mock functions so mock_im covers all cleanly */
    uintptr_t addrs[] = { base, base + sizeof(img), f_set, f_get, f_plain, f_check,
                          (uintptr_t)&mock_plain_tbl, (uintptr_t)&mock_check_tbl };
    uintptr_t lo = addrs[0], hi = addrs[0];
    for (size_t i = 0; i < sizeof(addrs)/sizeof(addrs[0]); i++) {
        if (addrs[i] < lo) lo = addrs[i];
        if (addrs[i] > hi) hi = addrs[i];
    }
    lo &= ~(uintptr_t)4095u;
    hi = (hi + 4096u + sizeof(mock_plain_tbl)) & ~(uintptr_t)4095u;

    syms[1].st_name = (Elf64_Word)off_set;
    syms[1].st_info = ELF64_ST_INFO(STB_GLOBAL, STT_FUNC);
    syms[1].st_shndx = 1;
    syms[1].st_value = (Elf64_Addr)(f_set - lo);
    syms[1].st_size = 64;

    syms[2].st_name = (Elf64_Word)off_get;
    syms[2].st_info = ELF64_ST_INFO(STB_GLOBAL, STT_FUNC);
    syms[2].st_shndx = 1;
    syms[2].st_value = (Elf64_Addr)(f_get - lo);
    syms[2].st_size = 64;

    /* Hash table at +0x800 */
    uintptr_t hash_addr = base + 0x800;
    if (use_gnu_hash) {
        uint32_t *gh = (uint32_t *)hash_addr;
        gh[0] = 1;  /* nbuckets = 1 */
        gh[1] = 1;  /* symoffset = 1 */
        gh[2] = 1;  /* bloom_size = 1 */
        gh[3] = 6;  /* bloom_shift = 6 */
        uint64_t *bloom = (uint64_t *)(gh + 4);
        bloom[0] = ~UINT64_C(0);
        uint32_t *buckets = (uint32_t *)(bloom + 1);
        buckets[0] = 1;
        uint32_t *chains = buckets + 1;
        chains[0] = (elf_gnu_hash(SYM_SET_OVERRIDE) & ~1u);      /* sym 1, continues */
        chains[1] = (elf_gnu_hash(SYM_GET_TABLE) & ~1u) | 1u;    /* sym 2, end of chain */
    } else {
        uint32_t *sh = (uint32_t *)hash_addr;
        sh[0] = 1; /* nbucket = 1 */
        sh[1] = 3; /* nchain = 3 */
        uint32_t *buckets = sh + 2;
        buckets[0] = 1;
        uint32_t *chains = buckets + 1;
        chains[0] = 0;
        chains[1] = 2;
        chains[2] = 0;
    }

    /* Dynamic array at +0x1000 */
    Elf64_Dyn *dyn = (Elf64_Dyn *)(img + 0x1000);
    int di = 0;
    dyn[di].d_tag = DT_SYMTAB;   dyn[di++].d_un.d_ptr = (Elf64_Addr)(uintptr_t)syms;
    dyn[di].d_tag = DT_STRTAB;   dyn[di++].d_un.d_ptr = (Elf64_Addr)(uintptr_t)strtab;
    dyn[di].d_tag = DT_STRSZ;    dyn[di++].d_un.d_val = str_pos;
    dyn[di].d_tag = DT_SYMENT;   dyn[di++].d_un.d_val = sizeof(Elf64_Sym);
    dyn[di].d_tag = use_gnu_hash ? DT_GNU_HASH : DT_HASH;
    dyn[di++].d_un.d_ptr = (Elf64_Addr)hash_addr;
    dyn[di].d_tag = DT_NULL;     dyn[di++].d_un.d_val = 0;

    /* Populate mock JNI tables */
    memset(&mock_plain_tbl, 0, sizeof(mock_plain_tbl));
    memset(&mock_check_tbl, 0, sizeof(mock_check_tbl));
    void **ps = (void **)&mock_plain_tbl;
    void **cs = (void **)&mock_check_tbl;
    for (size_t i = 4; i < sizeof(mock_plain_tbl) / sizeof(void *); i++) {
        ps[i] = (void *)f_plain;
        cs[i] = (void *)f_check;
    }

    memset(&mock_im, 0, sizeof(mock_im));
    mock_im.seen = 1;
    mock_im.base = lo;
    mock_im.count = 2;
    mock_im.ph[0].p_type = PT_LOAD;
    mock_im.ph[0].p_flags = PF_R | PF_X;
    mock_im.ph[0].p_vaddr = 0;
    mock_im.ph[0].p_memsz = hi - lo;
    mock_im.ph[1].p_type = PT_DYNAMIC;
    mock_im.ph[1].p_flags = PF_R;
    mock_im.ph[1].p_vaddr = (Elf64_Addr)((uintptr_t)dyn - lo);
    mock_im.ph[1].p_memsz = sizeof(Elf64_Dyn) * 8;

    mock_fn_set = f_set;
    mock_fn_get = f_get;
    mock_table_override = NULL;
    mock_set_override_calls = 0;
    mock_guard_post = 1;

    /* 1. Positive: PLAIN_ART_JNI + override==NULL */
    JNIEnv env_plain = &mock_plain_tbl;
    struct ArtBackend art = {0};
    assert(art_backend_resolve(&env_plain, &art) == 0);
    assert(art.original == &mock_plain_tbl);
    assert((uintptr_t)art.set_override == f_set);
    assert((uintptr_t)art.get_table == f_get);

    /* 2. Negative: CheckJNI env rejected */
    JNIEnv env_check = &mock_check_tbl;
    struct ArtBackend art_bad = {0};
    const char *stage = NULL;
    char bid[65];
    assert(resolve_impl(&env_check, &art_bad, &stage, bid) == 1);
    assert(strcmp(stage, "PLAIN_ART_JNI_MATCH") == 0);

    /* 3. Negative: non-null table_override_ rejected */
    mock_table_override = &mock_plain_tbl;
    assert(resolve_impl(&env_plain, &art_bad, &stage, bid) == 1);
    assert(strcmp(stage, "OVERRIDE_ZERO_CHECK") == 0);
    mock_table_override = NULL;

    /* 4. Negative: out-of-range JNI function slot rejected */
    void *saved_fn = mock_plain_tbl.CallBooleanMethodA;
    mock_plain_tbl.CallBooleanMethodA = (jboolean (*)(JNIEnv *, jobject, jmethodID, const jvalue *))(uintptr_t)0xdeadbeefULL;
    assert(resolve_impl(&env_plain, &art_bad, &stage, bid) == 1);
    assert(strcmp(stage, "PLAIN_ART_JNI_SLOTS") == 0);
    mock_plain_tbl.CallBooleanMethodA = (jboolean (*)(JNIEnv *, jobject, jmethodID, const jvalue *))saved_fn;

    /* 5. Negative: identical plain & check slots rejected */
    void *saved_chk = mock_check_tbl.GetVersion;
    mock_check_tbl.GetVersion = mock_plain_tbl.GetVersion;
    assert(resolve_impl(&env_plain, &art_bad, &stage, bid) == 1);
    assert(strcmp(stage, "PLAIN_ART_JNI_SLOTS") == 0);
    mock_check_tbl.GetVersion = (jint (*)(JNIEnv *))saved_chk;

    /* 6. Negative: guard_gate_post()==0 blocks both resolve & publish */
    mock_guard_post = 0;
    assert(art_backend_resolve(&env_plain, &art_bad) == 1);
    struct JNINativeInterface_ resident = mock_plain_tbl;
    assert(art_backend_publish(&env_plain, &art, &resident) == 1);
    assert(mock_set_override_calls == 0);
    mock_guard_post = 1;

    /* 7. Negative: race where override becomes non-null right before publish */
    mock_table_override = &mock_check_tbl;
    assert(art_backend_publish(&env_plain, &art, &resident) == 1);
    assert(mock_set_override_calls == 0);
    mock_table_override = NULL;

    /* 8. Positive: art_backend_publish succeeds and sets table_override_ */
    assert(art_backend_publish(&env_plain, &art, &resident) == 0);
    assert(mock_set_override_calls == 1);
    assert(mock_table_override == &resident);

    /* 9. Negative: corrupted DT_GNU_HASH without chain terminator terminates cleanly */
    if (use_gnu_hash) {
        uint32_t *gh = (uint32_t *)hash_addr;
        uint32_t *chains = (uint32_t *)((uint64_t *)(gh + 4) + 1) + 1;
        chains[1] &= ~1u; /* remove terminator bit */
        struct DynInfo di_corrupt = {0};
        assert(parse_dynamic(&mock_im, &di_corrupt, bid));
        Elf64_Sym sym_out = {0};
        assert(!lookup_gnu_hash(&mock_im, &di_corrupt, "NON_EXISTENT_SYMBOL", 19, &sym_out));
    }
}

/* Load a real ELF64 libart.so from disk into virtual-address layout and test parse_dynamic + lookup_gnu_hash */
static void test_real_libart_elf(const char *path, uint64_t exp_set_off, uint64_t exp_get_off) {
    FILE *f = fopen(path, "rb");
    assert(f != NULL);
    struct stat st;
    assert(fstat(fileno(f), &st) == 0 && st.st_size > 4096);
    unsigned char *raw = malloc((size_t)st.st_size);
    assert(raw != NULL);
    assert(fread(raw, 1, (size_t)st.st_size, f) == (size_t)st.st_size);
    fclose(f);

    Elf64_Ehdr eh;
    memcpy(&eh, raw, sizeof(eh));
    assert(memcmp(eh.e_ident, ELFMAG, SELFMAG) == 0 && eh.e_ident[EI_CLASS] == ELFCLASS64);
    assert(eh.e_phnum > 0 && eh.e_phnum <= 64);

    Elf64_Phdr ph[64];
    memcpy(ph, raw + eh.e_phoff, eh.e_phnum * sizeof(Elf64_Phdr));
    uintptr_t max_va = 0;
    for (size_t i = 0; i < eh.e_phnum; i++) {
        if (ph[i].p_type == PT_LOAD) {
            uintptr_t end = (uintptr_t)ph[i].p_vaddr + (uintptr_t)ph[i].p_memsz;
            if (end > max_va) max_va = end;
        }
    }
    unsigned char *vmem = calloc(1, max_va + 4096);
    assert(vmem != NULL);
    for (size_t i = 0; i < eh.e_phnum; i++) {
        if (ph[i].p_type == PT_LOAD && ph[i].p_filesz > 0) {
            memcpy(vmem + ph[i].p_vaddr, raw + ph[i].p_offset, ph[i].p_filesz);
        }
    }
    free(raw);

    struct Image im = {0};
    im.seen = 1;
    im.base = (uintptr_t)vmem;
    im.count = eh.e_phnum;
    memcpy(im.ph, ph, eh.e_phnum * sizeof(Elf64_Phdr));

    struct DynInfo dyn = {0};
    char bid[65] = {0};
    assert(parse_dynamic(&im, &dyn, bid));
    assert(strcmp(bid, "none") != 0);

    Elf64_Sym sym_set = {0}, sym_get = {0};
    assert(lookup_gnu_hash(&im, &dyn, SYM_SET_OVERRIDE, strlen(SYM_SET_OVERRIDE), &sym_set));
    assert(lookup_gnu_hash(&im, &dyn, SYM_GET_TABLE, strlen(SYM_GET_TABLE), &sym_get));
    assert(range(&im, im.base + sym_set.st_value, 4, PF_R | PF_X));
    assert(range(&im, im.base + sym_get.st_value, 4, PF_R | PF_X));
    if (exp_set_off) assert(sym_set.st_value == exp_set_off);
    if (exp_get_off) assert(sym_get.st_value == exp_get_off);

    printf("  REAL ELF PASS: %s | build_id=%s | SetTableOverride=0x%llx | GetFunctionTable=0x%llx\n",
           path, bid, (unsigned long long)sym_set.st_value, (unsigned long long)sym_get.st_value);
    free(vmem);
}

int main(int argc, char **argv) {
    /* read_cstr & path matching tests */
    char cbuf[32] = {0};
    assert(read_cstr((uintptr_t)"/apex/com.android.art", cbuf, sizeof(cbuf)));
    assert(strcmp(cbuf, "/apex/com.android.art") == 0);
    assert(art_path_match("/apex/com.android.art/lib64/libart.so"));
    assert(art_path_match("/apex/com.android.art@350090000/lib64/libart.so"));
    assert(art_path_match("/apex/com.android.art.release/lib64/libart.so"));
    assert(art_path_match("/apex/com.android.art.debug/lib64/libart.so"));
    assert(art_path_match("/system/lib64/libart.so"));
    assert(!art_path_match("/data/local/tmp/libart.so"));
    assert(!art_path_match("/apex/com.android.art/evil/lib64/libart.so"));
    assert(!art_path_match("/apex/com.android.art_evil/lib64/libart.so"));
    assert(!art_path_match(NULL));

    test_synthetic_resolve_and_publish(1); /* DT_GNU_HASH */
    test_synthetic_resolve_and_publish(0); /* DT_HASH SYSV fallback */

    for (int i = 1; i + 2 < argc; i += 3) {
        uint64_t exp_set = strtoull(argv[i + 1], NULL, 0);
        uint64_t exp_get = strtoull(argv[i + 2], NULL, 0);
        test_real_libart_elf(argv[i], exp_set, exp_get);
    }

    printf("PASS dynamic SDK 32-36 ART backend: DT_GNU_HASH + DT_HASH, PLAIN_ART_JNI + override==0, CheckJNI reject, override race reject, guard post gate, real ELF64 resolution\n");
    return 0;
}

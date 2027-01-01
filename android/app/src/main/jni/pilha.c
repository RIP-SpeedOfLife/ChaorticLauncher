// Só em x86 de 32 bits: a libjvm.so do Java 8 foi compilada sem alinhar a pilha em 16 bytes, e as funções
// do Android contam com isso. Cada função que ela chama de fora passa por um desvio que alinha e copia os argumentos.
// Os desvios ficam dentro desta biblioteca porque dlopen e dlsym olham de onde foram chamados.
#ifdef __i386__
#include <elf.h>
#include <link.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>

#define MAX 256
__attribute__((visibility("hidden"), used)) void *chaos_alvo[MAX];
extern char chaos_desvios[] __attribute__((visibility("hidden")));

__asm__(
".text\n"
".p2align 4\n"
"chaos_comum:\n"                               // pilha: numero, retorno, argumentos
"  pushl %ebp\n  movl %esp, %ebp\n  pushl %esi\n  pushl %edi\n"
"  subl $160, %esp\n  andl $-16, %esp\n"
"  leal 12(%ebp), %esi\n  movl %esp, %edi\n  movl $40, %ecx\n  cld\n  rep movsl\n"
"  movl 4(%ebp), %ecx\n"
"  call 1f\n1: popl %edx\n  addl $_GLOBAL_OFFSET_TABLE_+(.-1b), %edx\n"
"  call *chaos_alvo@GOTOFF(%edx,%ecx,4)\n"
"  leal -8(%ebp), %esp\n  popl %edi\n  popl %esi\n  popl %ebp\n  leal 4(%esp), %esp\n  ret\n"
".globl chaos_desvios\n.hidden chaos_desvios\n"
".p2align 4\n"
"chaos_desvios:\n"
".set n, 0\n"
".rept 256\n  .p2align 4\n  pushl $n\n  jmp chaos_comum\n  .set n, n+1\n.endr\n");

static int each(struct dl_phdr_info *i, size_t size, void *unused) {
    (void) size, (void) unused;
    if (!i->dlpi_name || !strstr(i->dlpi_name, "/libjvm.so")) return 0;
    const ElfW(Dyn) *d = NULL;
    for (int k = 0; k < i->dlpi_phnum; k++)
        if (i->dlpi_phdr[k].p_type == PT_DYNAMIC) d = (void *) (i->dlpi_addr + i->dlpi_phdr[k].p_vaddr);
    const ElfW(Rel) *rel = NULL;
    const ElfW(Sym) *sym = NULL;
    const char *str = NULL;
    size_t n = 0;
    for (; d && d->d_tag != DT_NULL; d++) {
        if (d->d_tag == DT_JMPREL) rel = (void *) (i->dlpi_addr + d->d_un.d_ptr);
        if (d->d_tag == DT_PLTRELSZ) n = d->d_un.d_val / sizeof *rel;
        if (d->d_tag == DT_SYMTAB) sym = (void *) (i->dlpi_addr + d->d_un.d_ptr);
        if (d->d_tag == DT_STRTAB) str = (void *) (i->dlpi_addr + d->d_un.d_ptr);
    }
    if (!rel || !sym || !str) return 1;
    for (size_t k = 0, used = 0; k < n && used < MAX; k++) {
        const ElfW(Sym) *s = &sym[ELF32_R_SYM(rel[k].r_info)];
        const char *name = str + s->st_name;
        // estas guardam ou trocam a própria pilha
        if (s->st_shndx != SHN_UNDEF || strstr(name, "jmp") || !strcmp(name, "vfork")) continue;
        void **slot = (void **) (i->dlpi_addr + rel[k].r_offset);
        mprotect((void *) ((uintptr_t) slot & ~4095u), 4096, PROT_READ | PROT_WRITE);
        chaos_alvo[used] = *slot;
        *slot = chaos_desvios + 16 * used++;
    }
    return 1;
}

void chaos_stack_fix(void) {
    dl_iterate_phdr(each, NULL);
}
#else
typedef int vazio;
#endif

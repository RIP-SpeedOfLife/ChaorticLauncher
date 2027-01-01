// Liga o Java do jogo dentro do processo do app, numa thread só dele.
#include <jni.h>
#include <android/log.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define LOG(...) do { printf("[chaortic] " __VA_ARGS__); printf("\n"); fflush(stdout); \
        __android_log_print(ANDROID_LOG_INFO, "chaortic", __VA_ARGS__); } while (0)

typedef jint (*CreateVM)(JavaVM **, void **, void *);

typedef struct {
    char **libs, **opts, **args;
    char *main_class, *exit_file;
    int nlibs, nopts, nargs;
} Start;

static Start S;

static char **strings(JNIEnv *e, jobjectArray a, int *n) {
    *n = (*e)->GetArrayLength(e, a);
    char **out = calloc((size_t) *n + 1, sizeof(char *));
    for (int i = 0; i < *n; i++) {
        jstring s = (*e)->GetObjectArrayElement(e, a, i);
        const char *c = (*e)->GetStringUTFChars(e, s, NULL);
        out[i] = strdup(c);
        (*e)->ReleaseStringUTFChars(e, s, c);
        (*e)->DeleteLocalRef(e, s);
    }
    return out;
}

static char *string(JNIEnv *e, jstring s) {
    const char *c = (*e)->GetStringUTFChars(e, s, NULL);
    char *out = strdup(c);
    (*e)->ReleaseStringUTFChars(e, s, c);
    return out;
}

// O jogo chama System.exit: guarda o código e termina só este processo.
static void leave(jint code) {
    int f = open(S.exit_file, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (f >= 0) {
        dprintf(f, "%d", code);
        close(f);
    }
    fflush(NULL);
    _exit(code & 255);
}

static void died(void) {
    LOG("O Java parou (abort).");
    leave(134);
}

static jint print(FILE *f, const char *fmt, va_list a) {
    int n = vfprintf(stdout, fmt, a);
    fflush(stdout);
    return n;
}

#ifdef __i386__
void chaos_stack_fix(void);
#endif

#ifndef __LP64__
static void *hold(size_t mb) {
    void *p = mmap(NULL, mb << 20, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    return p == MAP_FAILED ? NULL : p;
}

// Em 32 bits o Java quer a memória do jogo num pedaço só, e o espaço livre pode estar picado:
// pede de verdade, já com lugar para o código dele, e diminui até caber.
static void fit_heap(void) {
    for (int i = 0; i < S.nopts; i++) {
        if (strncmp(S.opts[i], "-Xmx", 4)) continue;
        int want = atoi(S.opts[i] + 4), mb = want;
        void *code = hold(130), *heap = NULL;
        while (!(heap = hold((size_t) mb + 32)) && mb > 256) mb = mb - 32 < 256 ? 256 : mb - 32;
        if (heap) munmap(heap, ((size_t) mb + 32) << 20);
        if (code) munmap(code, (size_t) 130 << 20);
        if (mb == want) return;
        LOG("Memória do jogo: %d MB em vez de %d, o maior pedaço livre.", mb, want);
        snprintf(S.opts[i], strlen(S.opts[i]) + 1, "-Xmx%dm", mb);
        return;
    }
}
#endif

static void *run(void *unused) {
    // O Android bloqueia alguns sinais nas threads dele; o Java precisa de todos livres na sua.
    sigset_t none;
    sigemptyset(&none);
    pthread_sigmask(SIG_SETMASK, &none, NULL);

    void *jvm = NULL;
    for (int i = 0; i < S.nlibs; i++) {
        void *h = dlopen(S.libs[i], RTLD_NOW | RTLD_GLOBAL);
        if (!h) LOG("Não abriu %s: %s", S.libs[i], dlerror());
        else if (strstr(S.libs[i], "/libjvm.so")) jvm = h;
    }
    CreateVM create = jvm ? (CreateVM) dlsym(jvm, "JNI_CreateJavaVM") : NULL;
    if (!create) {
        LOG("Sem libjvm.so.");
        leave(120);
    }
#ifdef __i386__
    chaos_stack_fix();
#endif
#ifndef __LP64__
    fit_heap();
#endif
    JavaVMOption *o = calloc((size_t) S.nopts + 3, sizeof *o);
    int n = 0;
    o[n].optionString = "vfprintf"; o[n++].extraInfo = (void *) print;
    o[n].optionString = "exit"; o[n++].extraInfo = (void *) leave;
    o[n].optionString = "abort"; o[n++].extraInfo = (void *) died;
    for (int i = 0; i < S.nopts; i++) o[n++].optionString = S.opts[i];
    JavaVMInitArgs init = {.version = 0x00010008, .nOptions = n, .options = o, .ignoreUnrecognized = JNI_TRUE};
    JavaVM *vm = NULL;
    JNIEnv *e = NULL;
    LOG("Ligando o Java...");
    jint r = create(&vm, (void **) &e, &init);
    if (r != JNI_OK) {
        LOG("O Java não ligou: %d", r);
        leave(121);
    }
    LOG("Java ligado. Abrindo %s", S.main_class);
    jclass c = (*e)->FindClass(e, S.main_class);
    jmethodID m = c ? (*e)->GetStaticMethodID(e, c, "main", "([Ljava/lang/String;)V") : NULL;
    if (m) {
        jobjectArray a = (*e)->NewObjectArray(e, S.nargs, (*e)->FindClass(e, "java/lang/String"), NULL);
        for (int i = 0; i < S.nargs; i++) {
            jstring s = (*e)->NewStringUTF(e, S.args[i]);
            (*e)->SetObjectArrayElement(e, a, i, s);
            (*e)->DeleteLocalRef(e, s);
        }
        (*e)->CallStaticVoidMethod(e, c, m, a);
    }
    int bad = (*e)->ExceptionCheck(e);
    if (bad) (*e)->ExceptionDescribe(e);
    fflush(NULL);
    // o jogo só acaba quando as outras threads dele acabam; o instalador do NeoForge deixa uma parada para sempre
    // e um erro já no começo deixaria as outras paradas numa tela preta
    if (!bad && !getenv("CHAOS_PASSOS")) (*vm)->DestroyJavaVM(vm);
    leave(bad ? 1 : 0);
    return NULL;
}

JNIEXPORT jint JNICALL
Java_io_github_ripspeedoflife_chaortic_Game_start(JNIEnv *e, jclass k, jstring log, jstring exit_file,
        jobjectArray env, jobjectArray libs, jobjectArray opts, jstring main_class, jobjectArray args) {
    char *path = string(e, log);
    int f = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_APPEND, 0600);
    free(path);
    if (f >= 0) {
        dup2(f, 1);
        dup2(f, 2);
        close(f);
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    int n;
    char **v = strings(e, env, &n);
    for (int i = 0; i + 1 < n; i += 2) setenv(v[i], v[i + 1], 1);
    // o Java usa a pasta do processo para caminhos como logs/latest.log
    const char *home = getenv("HOME");
    if (home && chdir(home)) LOG("Não entrou na pasta do jogo.");
    S.exit_file = string(e, exit_file);
    S.libs = strings(e, libs, &S.nlibs);
    S.opts = strings(e, opts, &S.nopts);
    S.args = strings(e, args, &S.nargs);
    S.main_class = string(e, main_class);
    pthread_attr_t a;
    pthread_attr_init(&a);
    pthread_attr_setstacksize(&a, 8u << 20);
    pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED);
    pthread_t t;
    return pthread_create(&t, &a, run, NULL);
}

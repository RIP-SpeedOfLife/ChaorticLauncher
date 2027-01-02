// Abre o Java pela biblioteca, como o app faz: o "java" de 32 bits do Java 8 nao roda em Android novo.
#include <dlfcn.h>
#include <jni.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>

void chaos_stack_fix(void); // pilha.c, do app
static int n, out;
static char **a;

static int start(void) { // abre_java <libjvm.so> <opcoes...> -- <Classe> <argumento>
    // o Java 8 fecha um arquivo de um jeito que o Android novo proibe; o app tambem desliga essa checagem
    void (*fdsan)(int) = (void (*)(int)) dlsym(RTLD_DEFAULT, "android_fdsan_set_error_level");
    if (fdsan) fdsan(0);
    void *lib = dlopen(a[1], RTLD_NOW | RTLD_GLOBAL);
    if (!lib) { puts(dlerror()); return 1; }
    chaos_stack_fix();
    jint (*create)(JavaVM **, JNIEnv **, void *) = (void *) dlsym(lib, "JNI_CreateJavaVM");
    JavaVMOption o[16];
    int i = 2, k = 0;
    for (; i < n && strcmp(a[i], "--"); i++) if (k < 16) o[k++] = (JavaVMOption){a[i], NULL};
    if (i + 2 >= n) return 2;
    JavaVM *vm; JNIEnv *e;
    JavaVMInitArgs args = {JNI_VERSION_1_6, k, o, JNI_FALSE};
    if (create(&vm, &e, &args)) { puts("o Java nao abriu"); return 3; }
    jclass c = (*e)->FindClass(e, a[i + 1]);
    jobjectArray s = (*e)->NewObjectArray(e, 1, (*e)->FindClass(e, "java/lang/String"), (*e)->NewStringUTF(e, a[i + 2]));
    if (c) (*e)->CallStaticVoidMethod(e, c, (*e)->GetStaticMethodID(e, c, "main", "([Ljava/lang/String;)V"), s);
    if ((*e)->ExceptionCheck(e)) { (*e)->ExceptionDescribe(e); return 4; }
    (*vm)->DestroyJavaVM(vm);
    return 0;
}

static void *run(void *unused) { out = start(); return NULL; }

int main(int argc, char **argv) { // na thread principal esse Java cai; o app tambem usa uma so para ele
    n = argc; a = argv;
    pthread_attr_t at; pthread_t th;
    pthread_attr_init(&at); pthread_attr_setstacksize(&at, 8 << 20);
    pthread_create(&th, &at, run, NULL); pthread_join(th, NULL);
    return out;
}

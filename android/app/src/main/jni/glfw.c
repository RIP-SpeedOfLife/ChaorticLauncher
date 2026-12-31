// Um GLFW feito para o Android: uma janela só, que é a tela do app. O LWJGL original carrega esta biblioteca
// no lugar do libglfw.so. Os toques chegam pelo app (Game.java) e são entregues em glfwPollEvents.
#include <jni.h>
#include <EGL/egl.h>
#include <android/native_window_jni.h>
#include <dlfcn.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define API __attribute__((visibility("default")))
#define SAY(...) do { printf("[chaortic] " __VA_ARGS__); printf("\n"); fflush(stdout); } while (0)

enum { RELEASE, PRESS, REPEAT };
enum { FOCUSED = 0x20001, ICONIFIED = 0x20002, RESIZABLE = 0x20003, VISIBLE = 0x20004, HOVERED = 0x2000B,
    CLIENT_API = 0x22001, MAJOR = 0x22002, MINOR = 0x22003, PROFILE = 0x22008,
    CURSOR = 0x33001, NORMAL = 0x34001, DISABLED = 0x34003 };

typedef struct Window Window;
typedef struct Monitor Monitor;
typedef struct { int width, height, red, green, blue, refresh; } VidMode;
typedef struct { unsigned short *red, *green, *blue; unsigned int size; } Ramp;
typedef void (*ErrorFn)(int, const char *);
typedef void (*IntsFn)(Window *, int, int);
typedef void (*IntFn)(Window *, int);
typedef void (*WindowFn)(Window *);
typedef void (*KeyFn)(Window *, int, int, int, int);
typedef void (*CharFn)(Window *, unsigned int);
typedef void (*CharModsFn)(Window *, unsigned int, int);
typedef void (*MouseFn)(Window *, int, int, int);
typedef void (*PosFn)(Window *, double, double);
typedef void (*ScaleFn)(Window *, float, float);
typedef void (*DropFn)(Window *, int, const char **);
typedef void (*MonitorFn)(Monitor *, int);
typedef void (*JoyFn)(int, int);

struct Monitor { void *user; };
struct Window {
    int close, visible, cursor_mode, w, h;
    int hidden;                         // SDL: esta janela não aparece, então não ocupa a tela
    double x, y;
    void *user;
    Monitor *monitor;
    EGLSurface surface;
    EGLContext context;
    ANativeWindow *native;              // a tela em uso pelo EGL agora
    char keys[512], buttons[8];
    IntsFn pos, size, fbsize;
    WindowFn closing, refresh;
    IntFn focus, iconify, maximize, enter;
    ScaleFn scale;
    KeyFn key;
    CharFn chr;
    CharModsFn chrmods;
    MouseFn mouse;
    PosFn cursor, scroll;
    DropFn drop;
};

// ---------- o que o app manda ----------
enum { E_KEY, E_CHAR, E_MOUSE, E_POS, E_LOOK, E_SCROLL, E_SIZE, E_FOCUS };
typedef struct { int type, a, b, c; double x, y; } Event;
#define QUEUE 1024

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wake = PTHREAD_COND_INITIALIZER, released = PTHREAD_COND_INITIALIZER;
static Event queue[QUEUE];
static int head, count, posted;
static ANativeWindow *wanted;           // a tela que o Android ofereceu (NULL com o app em segundo plano)
static int changed, screen_w = 1280, screen_h = 720;
static float refresh_rate = 60;
static atomic_int grabbed;

static Monitor monitor;
static VidMode mode;
static Window *window;
static _Thread_local Window *current;
static ErrorFn error_fn;
static MonitorFn monitor_fn;
static JoyFn joy_fn;
static int es_version; // 30, 31 ou 32
static int hint_api = 0x30001, hint_major = 1, hint_minor, hint_visible = 1;
static double time_base;
static char *clipboard;

static void push(Event e) {
    pthread_mutex_lock(&lock);
    Event *last = count ? &queue[(head + count - 1) % QUEUE] : NULL;
    if (last && e.type == E_LOOK && last->type == E_LOOK) {
        last->x += e.x;
        last->y += e.y;
    } else if (last && e.type == E_POS && last->type == E_POS) *last = e;
    else if (count < QUEUE) queue[(head + count++) % QUEUE] = e;
    pthread_cond_signal(&wake);
    pthread_mutex_unlock(&lock);
}

#define NATIVE(r, name) JNIEXPORT r JNICALL Java_io_github_ripspeedoflife_chaortic_Game_##name

NATIVE(void, surface)(JNIEnv *e, jclass k, jobject s, jint w, jint h, jfloat hz) {
    ANativeWindow *n = s ? ANativeWindow_fromSurface(e, s) : NULL;
    pthread_mutex_lock(&lock);
    ANativeWindow *old = wanted;
    wanted = n;
    changed = 1;
    if (n) {
        screen_w = w;
        screen_h = h;
        if (hz > 0) refresh_rate = hz;
    } else if (window && window->native) {
        // Espera o jogo largar a tela, mas nunca trava o app por causa disso.
        struct timespec t;
        clock_gettime(CLOCK_REALTIME, &t);
        t.tv_sec += 1;
        while (window && window->native && !pthread_cond_timedwait(&released, &lock, &t));
    }
    pthread_mutex_unlock(&lock);
    if (old) ANativeWindow_release(old);
    if (n) push((Event) {.type = E_SIZE, .a = w, .b = h});
}
NATIVE(void, focus)(JNIEnv *e, jclass k, jboolean on) { push((Event) {.type = E_FOCUS, .a = on}); }
NATIVE(void, key)(JNIEnv *e, jclass k, jint key, jint action, jint mods) {
    push((Event) {.type = E_KEY, .a = key, .b = action, .c = mods});
}
NATIVE(void, chr)(JNIEnv *e, jclass k, jint cp) { push((Event) {.type = E_CHAR, .a = cp}); }
NATIVE(void, mouse)(JNIEnv *e, jclass k, jint b, jint action) { push((Event) {.type = E_MOUSE, .a = b, .b = action}); }
NATIVE(void, cursor)(JNIEnv *e, jclass k, jfloat x, jfloat y) { push((Event) {.type = E_POS, .x = x, .y = y}); }
NATIVE(void, look)(JNIEnv *e, jclass k, jfloat x, jfloat y) { push((Event) {.type = E_LOOK, .x = x, .y = y}); }
NATIVE(void, scroll)(JNIEnv *e, jclass k, jfloat y) { push((Event) {.type = E_SCROLL, .y = y}); }
NATIVE(jboolean, grabbed)(JNIEnv *e, jclass k) { return atomic_load(&grabbed) != 0; }

// ---------- EGL (pelo MobileGlues, que traduz o OpenGL do PC) ----------
static void *gl;
static EGLDisplay display = EGL_NO_DISPLAY;
static EGLConfig config;
#define EGL_FUNCS(X) X(eglGetDisplay) X(eglInitialize) X(eglBindAPI) X(eglChooseConfig) X(eglGetConfigAttrib) \
    X(eglCreateContext) X(eglDestroyContext) X(eglCreateWindowSurface) X(eglCreatePbufferSurface) \
    X(eglDestroySurface) X(eglMakeCurrent) X(eglSwapBuffers) X(eglSwapInterval) X(eglGetError)
#define DECLARE(f) static typeof(&f) p_##f;
EGL_FUNCS(DECLARE)

static void fail(int code, const char *text) {
    SAY("%s (EGL 0x%x)", text, p_eglGetError ? p_eglGetError() : 0);
    if (error_fn) error_fn(code, text);
}

static int start_egl(void) {
    if (display != EGL_NO_DISPLAY) return 1;
    const char *name = getenv("CHAOS_GL");
    gl = dlopen(name ? name : "libmobileglues.so", RTLD_NOW | RTLD_GLOBAL);
    void *sys = dlopen("libEGL.so", RTLD_NOW | RTLD_GLOBAL);
    if (!gl) SAY("gráficos: %s", dlerror());
#define LOAD(f) p_##f = gl ? (typeof(p_##f)) dlsym(gl, #f) : NULL; \
        if (!p_##f && sys) p_##f = (typeof(p_##f)) dlsym(sys, #f); if (!p_##f) return 0;
    EGL_FUNCS(LOAD)
    EGLDisplay d = p_eglGetDisplay(EGL_DEFAULT_DISPLAY);
    if (d == EGL_NO_DISPLAY || !p_eglInitialize(d, NULL, NULL)) return 0;
    p_eglBindAPI(EGL_OPENGL_ES_API);
    EGLint n = 0, want[] = {EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
            EGL_DEPTH_SIZE, 24, EGL_SURFACE_TYPE, EGL_WINDOW_BIT | EGL_PBUFFER_BIT,
            EGL_RENDERABLE_TYPE, 0x40 /* ES3 */, EGL_NONE};
    if (!p_eglChooseConfig(d, want, &config, 1, &n) || !n) return 0;
    display = d;
    return 1;
}

// Com a tela do Android quando existe; sem ela, um quadrinho invisível, para o jogo não perder o contexto.
static EGLSurface make_surface(Window *w) {
    pthread_mutex_lock(&lock);
    changed = 0;
    ANativeWindow *n = w->hidden ? NULL : wanted;
    if (n) ANativeWindow_acquire(n);
    pthread_mutex_unlock(&lock);
    EGLSurface s = EGL_NO_SURFACE;
    if (n) {
        EGLint format = 0;
        p_eglGetConfigAttrib(display, config, EGL_NATIVE_VISUAL_ID, &format);
        ANativeWindow_setBuffersGeometry(n, 0, 0, format);
        s = p_eglCreateWindowSurface(display, config, n, NULL);
        if (s == EGL_NO_SURFACE) {
            SAY("a tela não abriu: EGL 0x%x", p_eglGetError());
            ANativeWindow_release(n);
            n = NULL;
        }
    }
    if (s == EGL_NO_SURFACE) {
        EGLint tiny[] = {EGL_WIDTH, 16, EGL_HEIGHT, 16, EGL_NONE};
        s = p_eglCreatePbufferSurface(display, config, tiny);
    }
    pthread_mutex_lock(&lock);
    w->native = n;
    pthread_mutex_unlock(&lock);
    return s;
}

static void drop_surface(Window *w) {
    if (w->surface != EGL_NO_SURFACE) p_eglDestroySurface(display, w->surface);
    w->surface = EGL_NO_SURFACE;
    pthread_mutex_lock(&lock);
    ANativeWindow *n = w->native;
    w->native = NULL;
    pthread_cond_broadcast(&released);
    pthread_mutex_unlock(&lock);
    if (n) ANativeWindow_release(n);
}

// O tradutor dos comandos antigos (SimpleFPEWrapper, até a 1.16.5) guarda o estado de cada contexto e
// junta desenhos pequenos: precisa ser avisado da troca de contexto e do fim de cada quadro, senão o
// começo do jogo vai para o estado errado (tela preta) ou some um pedaço do quadro (piscadas).
static EGLBoolean (*old_make)(EGLDisplay, EGLSurface, EGLSurface, EGLContext);
static EGLBoolean (*old_swap)(EGLDisplay, EGLSurface);
static void find_old(void) {
    const char *mg = getenv("CHAOS_GL"), *end = mg ? strrchr(mg, '/') : NULL;
    if (old_swap || !end) return;
    char f[1024];
    snprintf(f, sizeof f, "%.*s/libSimpleFPEWrapper.so", (int) (end - mg), mg);
    void *h = dlopen(f, RTLD_NOW | RTLD_NOLOAD);        // só se o jogo já carregou
    if (!h) return;
    *(void **) &old_make = dlsym(h, "eglMakeCurrent");
    *(void **) &old_swap = dlsym(h, "eglSwapBuffers");
}
static int make_current(EGLSurface s, EGLContext c) {
    int ok = p_eglMakeCurrent(display, s, s, c);
    find_old();
    if (ok && old_make) old_make(display, s, s, c);
    return ok;
}

// ---------- começo, erros e tempo ----------
static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double) t.tv_sec + (double) t.tv_nsec / 1e9;
}
API int glfwInit(void) {
    if (!time_base) time_base = now();
    return 1;
}
API void glfwTerminate(void) {}
API void glfwInitHint(int h, int v) {}
API void glfwInitAllocator(const void *a) {}
API void glfwGetVersion(int *a, int *b, int *c) {
    if (a) *a = 3;
    if (b) *b = 4;
    if (c) *c = 0;
}
API const char *glfwGetVersionString(void) { return "3.4.0 Chaortic Android"; }
API int glfwGetError(const char **d) {
    if (d) *d = NULL;
    return 0;
}
API ErrorFn glfwSetErrorCallback(ErrorFn f) {
    ErrorFn o = error_fn;
    error_fn = f;
    return o;
}
API int glfwGetPlatform(void) { return 0x60005; }
API int glfwPlatformSupported(int p) { return p == 0x60005; }
API double glfwGetTime(void) { return now() - time_base; }
API void glfwSetTime(double t) { time_base = now() - t; }
static uint64_t now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t) t.tv_sec * 1000000000ull + (uint64_t) t.tv_nsec;
}
// em milissegundos: a LWJGL 2 imitada conta com isso
API uint64_t glfwGetTimerValue(void) { return now_ns() / 1000000ull; }
API uint64_t glfwGetTimerFrequency(void) { return 1000ull; }

// ---------- monitor ----------
static const VidMode *video(void) {
    mode = (VidMode) {screen_w, screen_h, 8, 8, 8, (int) lroundf(refresh_rate)};
    return &mode;
}
API Monitor **glfwGetMonitors(int *n) {
    static Monitor *all[1] = {&monitor};
    if (n) *n = 1;
    return all;
}
API Monitor *glfwGetPrimaryMonitor(void) { return &monitor; }
API void glfwGetMonitorPos(Monitor *m, int *x, int *y) {
    if (x) *x = 0;
    if (y) *y = 0;
}
API void glfwGetMonitorWorkarea(Monitor *m, int *x, int *y, int *w, int *h) {
    glfwGetMonitorPos(m, x, y);
    if (w) *w = screen_w;
    if (h) *h = screen_h;
}
API void glfwGetMonitorPhysicalSize(Monitor *m, int *w, int *h) {
    if (w) *w = 220;
    if (h) *h = 130;
}
API void glfwGetMonitorContentScale(Monitor *m, float *x, float *y) {
    if (x) *x = 1;
    if (y) *y = 1;
}
API const char *glfwGetMonitorName(Monitor *m) { return "Android"; }
API void glfwSetMonitorUserPointer(Monitor *m, void *p) { m->user = p; }
API void *glfwGetMonitorUserPointer(Monitor *m) { return m->user; }
API MonitorFn glfwSetMonitorCallback(MonitorFn f) {
    MonitorFn o = monitor_fn;
    monitor_fn = f;
    return o;
}
API const VidMode *glfwGetVideoModes(Monitor *m, int *n) {
    if (n) *n = 1;
    return video();
}
API const VidMode *glfwGetVideoMode(Monitor *m) { return video(); }
API void glfwSetGamma(Monitor *m, float g) {}
API const Ramp *glfwGetGammaRamp(Monitor *m) { return NULL; }
API void glfwSetGammaRamp(Monitor *m, const Ramp *r) {}

// ---------- janela ----------
API void glfwDefaultWindowHints(void) {
    hint_api = 0x30001;
    hint_major = 1;
    hint_minor = 0;
    hint_visible = 1;
}
API void glfwWindowHint(int h, int v) {
    if (h == CLIENT_API) hint_api = v;
    else if (h == MAJOR) hint_major = v;
    else if (h == MINOR) hint_minor = v;
    else if (h == VISIBLE) hint_visible = v;
}
API void glfwWindowHintString(int h, const char *v) {}

static EGLContext make_context(EGLContext share, const Window *w) {
    for (int minor = 2; minor >= 0; minor--) {
        EGLint a[] = {0x3098, 3, 0x30FB, minor, EGL_NONE};
        EGLContext c = p_eglCreateContext(display, config, share, a);
        if (c == EGL_NO_CONTEXT) continue;
        es_version = 30 + minor;
        SAY("OpenGL ES 3.%d, tela %dx%d", minor, w->w, w->h);
        return c;
    }
    return EGL_NO_CONTEXT;
}
API Window *glfwCreateWindow(int width, int height, const char *title, Monitor *m, Window *share) {
    if (hint_api != 0 && !start_egl()) {
        fail(0x10006, "Os graficos do aparelho nao abriram");
        return NULL;
    }
    // O app abre junto com o jogo: espera a primeira tela chegar.
    for (int i = 0; i < 500 && !wanted; i++) usleep(10000);
    Window *w = calloc(1, sizeof *w);
    w->visible = hint_visible;
    w->cursor_mode = NORMAL;
    w->monitor = m;
    w->w = screen_w;
    w->h = screen_h;
    if (hint_api != 0) {
        w->context = make_context(share ? share->context : EGL_NO_CONTEXT, w);
        if (w->context == EGL_NO_CONTEXT) {
            fail(0x10007, "O aparelho nao tem OpenGL ES 3");
            free(w);
            return NULL;
        }
        w->surface = make_surface(w);
    }
    if (!window) window = w;
    return w;
}
API void glfwDestroyWindow(Window *w) {
    if (!w) return;
    if (current == w) {
        make_current(EGL_NO_SURFACE, EGL_NO_CONTEXT);
        current = NULL;
    }
    if (w->context != EGL_NO_CONTEXT) {
        drop_surface(w);
        p_eglDestroyContext(display, w->context);
    }
    pthread_mutex_lock(&lock);
    if (window == w) window = NULL;
    pthread_mutex_unlock(&lock);
    free(w);
}
API int glfwWindowShouldClose(Window *w) { return w->close; }
API void glfwSetWindowShouldClose(Window *w, int v) { w->close = v; }
API void glfwSetWindowTitle(Window *w, const char *t) {}
API const char *glfwGetWindowTitle(Window *w) { return "Minecraft"; }
API void glfwSetWindowIcon(Window *w, int n, const void *i) {}
API void glfwGetWindowPos(Window *w, int *x, int *y) { glfwGetMonitorPos(NULL, x, y); }
API void glfwSetWindowPos(Window *w, int x, int y) {}
API void glfwGetWindowSize(Window *w, int *x, int *y) {
    if (x) *x = w->w;
    if (y) *y = w->h;
}
API void glfwSetWindowSizeLimits(Window *w, int a, int b, int c, int d) {}
API void glfwSetWindowAspectRatio(Window *w, int a, int b) {}
API void glfwSetWindowSize(Window *w, int x, int y) {}
API void glfwGetFramebufferSize(Window *w, int *x, int *y) { glfwGetWindowSize(w, x, y); }
API void glfwGetWindowFrameSize(Window *w, int *a, int *b, int *c, int *d) {
    if (a) *a = 0;
    if (b) *b = 0;
    if (c) *c = 0;
    if (d) *d = 0;
}
API void glfwGetWindowContentScale(Window *w, float *x, float *y) { glfwGetMonitorContentScale(NULL, x, y); }
API float glfwGetWindowOpacity(Window *w) { return 1; }
API void glfwSetWindowOpacity(Window *w, float o) {}
API void glfwIconifyWindow(Window *w) {}
API void glfwRestoreWindow(Window *w) {}
API void glfwMaximizeWindow(Window *w) {}
API void glfwShowWindow(Window *w) { w->visible = 1; }
API void glfwHideWindow(Window *w) { w->visible = 0; }
API void glfwFocusWindow(Window *w) {}
API void glfwRequestWindowAttention(Window *w) {}
API Monitor *glfwGetWindowMonitor(Window *w) { return w->monitor; }
API void glfwSetWindowMonitor(Window *w, Monitor *m, int x, int y, int a, int b, int r) { w->monitor = m; }
API int glfwGetWindowAttrib(Window *w, int a) {
    switch (a) {
        case FOCUSED: case HOVERED: case RESIZABLE: return 1;
        case ICONIFIED: return 0;
        case VISIBLE: return w->visible;
        case CLIENT_API: return hint_api;
        case MAJOR: return hint_major;
        case MINOR: return hint_minor;
        default: return 0;
    }
}
API void glfwSetWindowAttrib(Window *w, int a, int v) {}
API void glfwSetWindowUserPointer(Window *w, void *p) { w->user = p; }
API void *glfwGetWindowUserPointer(Window *w) { return w->user; }

#define SETTER(name, type, field) API type name(Window *w, type f) { type o = w->field; w->field = f; return o; }
SETTER(glfwSetWindowPosCallback, IntsFn, pos)
SETTER(glfwSetWindowSizeCallback, IntsFn, size)
SETTER(glfwSetWindowCloseCallback, WindowFn, closing)
SETTER(glfwSetWindowRefreshCallback, WindowFn, refresh)
SETTER(glfwSetWindowFocusCallback, IntFn, focus)
SETTER(glfwSetWindowIconifyCallback, IntFn, iconify)
SETTER(glfwSetWindowMaximizeCallback, IntFn, maximize)
SETTER(glfwSetFramebufferSizeCallback, IntsFn, fbsize)
SETTER(glfwSetWindowContentScaleCallback, ScaleFn, scale)
SETTER(glfwSetKeyCallback, KeyFn, key)
SETTER(glfwSetCharCallback, CharFn, chr)
SETTER(glfwSetCharModsCallback, CharModsFn, chrmods)
SETTER(glfwSetMouseButtonCallback, MouseFn, mouse)
SETTER(glfwSetCursorPosCallback, PosFn, cursor)
SETTER(glfwSetCursorEnterCallback, IntFn, enter)
SETTER(glfwSetScrollCallback, PosFn, scroll)
SETTER(glfwSetDropCallback, DropFn, drop)

// Digitação com sugestões (26.1 em diante chama): o teclado do Android já manda o texto pronto.
API void *glfwSetPreeditCallback(Window *w, void *f) { return NULL; }
API void *glfwSetIMEStatusCallback(Window *w, void *f) { return NULL; }
API void *glfwSetPreeditCandidateCallback(Window *w, void *f) { return NULL; }
API void glfwSetPreeditCursorRectangle(Window *w, int x, int y, int cw, int ch) {}
API void glfwGetPreeditCursorRectangle(Window *w, int *x, int *y, int *cw, int *ch) {
    glfwGetMonitorPos(NULL, x, y);
    glfwGetMonitorPos(NULL, cw, ch);
}
API void glfwResetPreeditText(Window *w) {}
API unsigned *glfwGetPreeditCandidate(Window *w, int i, int *n) {
    if (n) *n = 0;
    return NULL;
}

// ---------- eventos ----------
static void deliver(Window *w, Event e) {
    switch (e.type) {
        case E_KEY:
            if (e.a >= 0 && e.a < 512) w->keys[e.a] = e.b != RELEASE;
            if (w->key) w->key(w, e.a, 0, e.b, e.c);
            break;
        case E_CHAR:
            if (w->chr) w->chr(w, (unsigned) e.a);
            if (w->chrmods) w->chrmods(w, (unsigned) e.a, 0);
            break;
        case E_MOUSE:
            if (e.a >= 0 && e.a < 8) w->buttons[e.a] = (char) e.b;
            if (w->mouse) w->mouse(w, e.a, e.b, 0);
            break;
        case E_POS:                     // só vale nos menus
            if (w->cursor_mode == DISABLED) break;
            w->x = e.x;
            w->y = e.y;
            if (w->cursor) w->cursor(w, w->x, w->y);
            break;
        case E_LOOK:                    // só vale com a câmera presa
            if (w->cursor_mode != DISABLED) break;
            w->x += e.x;
            w->y += e.y;
            if (w->cursor) w->cursor(w, w->x, w->y);
            break;
        case E_SCROLL:
            if (w->scroll) w->scroll(w, 0, e.y);
            break;
        case E_SIZE:
            // avisa sempre: o jogo pede 854x480 e só descobre o tamanho verdadeiro por aqui
            w->w = e.a;
            w->h = e.b;
            if (w->size) w->size(w, w->w, w->h);
            if (w->fbsize) w->fbsize(w, w->w, w->h);
            break;
        case E_FOCUS:
            if (w->focus) w->focus(w, e.a);
            break;
    }
}
API void glfwPollEvents(void) {
    pthread_mutex_lock(&lock);
    posted = 0;
    int n = count;                      // só os que já estavam na fila
    while (n-- > 0 && count && window) {
        Event e = queue[head];
        head = (head + 1) % QUEUE;
        count--;
        Window *w = window;
        pthread_mutex_unlock(&lock);
        deliver(w, e);
        pthread_mutex_lock(&lock);
    }
    pthread_mutex_unlock(&lock);
}
API void glfwWaitEventsTimeout(double s) {
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    double until = (double) t.tv_sec + (double) t.tv_nsec / 1e9 + (s > 0 ? s : 0);
    t.tv_sec = (time_t) until;
    t.tv_nsec = (long) ((until - (double) t.tv_sec) * 1e9);
    pthread_mutex_lock(&lock);
    while (!count && !posted && !pthread_cond_timedwait(&wake, &lock, &t));
    pthread_mutex_unlock(&lock);
    glfwPollEvents();
}
API void glfwWaitEvents(void) { glfwWaitEventsTimeout(1); }
API void glfwPostEmptyEvent(void) {
    pthread_mutex_lock(&lock);
    posted = 1;
    pthread_cond_signal(&wake);
    pthread_mutex_unlock(&lock);
}

// ---------- teclado, mouse e controle ----------
API int glfwGetInputMode(Window *w, int m) { return m == CURSOR ? w->cursor_mode : 0; }
API void glfwSetInputMode(Window *w, int m, int v) {
    if (m != CURSOR) return;
    w->cursor_mode = v;
    atomic_store(&grabbed, v == DISABLED);
}
API int glfwRawMouseMotionSupported(void) { return 0; }
API const char *glfwGetKeyName(int key, int scan) {
    static char name[2];
    if (key < 33 || key > 96) return NULL;
    name[0] = (char) (key >= 'A' && key <= 'Z' ? key + 32 : key);
    return name;
}
API int glfwGetKeyScancode(int key) { return key; }
API int glfwGetKey(Window *w, int k) { return k >= 0 && k < 512 ? w->keys[k] : 0; }
API int glfwGetMouseButton(Window *w, int b) { return b >= 0 && b < 8 ? w->buttons[b] : 0; }
API void glfwGetCursorPos(Window *w, double *x, double *y) {
    if (x) *x = w->x;
    if (y) *y = w->y;
}
API void glfwSetCursorPos(Window *w, double x, double y) {
    w->x = x;
    w->y = y;
}
API void *glfwCreateCursor(const void *i, int x, int y) { return &monitor; }
API void *glfwCreateStandardCursor(int s) { return &monitor; }
API void glfwDestroyCursor(void *c) {}
API void glfwSetCursor(Window *w, void *c) {}
API int glfwJoystickPresent(int j) { return 0; }
API const float *glfwGetJoystickAxes(int j, int *n) {
    if (n) *n = 0;
    return NULL;
}
API const unsigned char *glfwGetJoystickButtons(int j, int *n) {
    if (n) *n = 0;
    return NULL;
}
API const unsigned char *glfwGetJoystickHats(int j, int *n) {
    if (n) *n = 0;
    return NULL;
}
API const char *glfwGetJoystickName(int j) { return NULL; }
API const char *glfwGetJoystickGUID(int j) { return NULL; }
API void glfwSetJoystickUserPointer(int j, void *p) {}
API void *glfwGetJoystickUserPointer(int j) { return NULL; }
API int glfwJoystickIsGamepad(int j) { return 0; }
API JoyFn glfwSetJoystickCallback(JoyFn f) {
    JoyFn o = joy_fn;
    joy_fn = f;
    return o;
}
API int glfwUpdateGamepadMappings(const char *s) { return 1; }
API const char *glfwGetGamepadName(int j) { return NULL; }
API int glfwGetGamepadState(int j, void *s) { return 0; }
API void glfwSetClipboardString(Window *w, const char *s) {
    char *n = strdup(s ? s : "");
    free(clipboard);
    clipboard = n;
}
API const char *glfwGetClipboardString(Window *w) { return clipboard ? clipboard : ""; }

// ---------- desenho ----------
API void glfwMakeContextCurrent(Window *w) {
    if (!w || w->context == EGL_NO_CONTEXT) {
        if (display != EGL_NO_DISPLAY) make_current(EGL_NO_SURFACE, EGL_NO_CONTEXT);
        current = NULL;
        return;
    }
    if (w->surface == EGL_NO_SURFACE) w->surface = make_surface(w);
    if (make_current(w->surface, w->context)) current = w;
    else fail(0x10008, "Nao deu para desenhar na tela");
}
API Window *glfwGetCurrentContext(void) { return current; }
API void glfwSwapInterval(int i) {
    if (current) p_eglSwapInterval(display, i);
}
API void glfwSwapBuffers(Window *w) {
    if (w->context == EGL_NO_CONTEXT) return;
    pthread_mutex_lock(&lock);
    int c = changed;
    pthread_mutex_unlock(&lock);
    int ok = c ? 0 : (find_old(), old_swap ? old_swap : p_eglSwapBuffers)(display, w->surface);
    if (!ok) {                          // a tela saiu, voltou ou mudou de tamanho
        if (!c && p_eglGetError() == 0x300E) SAY("o aparelho perdeu os graficos");
        make_current(EGL_NO_SURFACE, EGL_NO_CONTEXT);
        drop_surface(w);
        w->surface = make_surface(w);
        make_current(w->surface, w->context);
    }
    if (!w->native) usleep(50000);      // em segundo plano, quase não gasta bateria
}
API int glfwExtensionSupported(const char *s) { return 0; }
// O 26.2 deixa GL_UNPACK_IMAGE_HEIGHT ligado depois das 6 faces do fundo do menu. Textura 2D devia
// ignorar esse valor, mas há driver (o do emulador do Android) que usa e trava: zera antes.
#define IMAGE_HEIGHT 0x806E
static void (*real_store)(unsigned, int);
static void (*real_sub2d)(unsigned, int, int, int, int, int, unsigned, unsigned, const void *);
static int image_height;
static void pixel_store(unsigned name, int v) {
    if (name == IMAGE_HEIGHT) image_height = v;
    real_store(name, v);
}
static void tex_sub_2d(unsigned t, int level, int x, int y, int w, int h, unsigned f, unsigned type, const void *data) {
    if (image_height && real_store) real_store(IMAGE_HEIGHT, 0);
    real_sub2d(t, level, x, y, w, h, f, type, data);
    if (image_height && real_store) real_store(IMAGE_HEIGHT, image_height);
}
// O 26.2 desenha tudo com este comando, que só existe do OpenGL ES 3.2 em diante.
// No 3.1 o mesmo desenho sai pelo comando indireto, que aceita o "base vertex".
static void draw_base(unsigned prim, int count, unsigned type, const void *at, int times, int base) {
    static void (*plain)(unsigned, int, unsigned, const void *, int);
    static void (*indirect)(unsigned, unsigned, const void *);
    static void (*gen)(int, unsigned *), (*bind)(unsigned, unsigned);
    static void (*fill)(unsigned, ptrdiff_t, const void *, unsigned);
    static unsigned buffer;
    if (!plain) {
        *(void **) &plain = dlsym(gl, "glDrawElementsInstanced");
        *(void **) &indirect = dlsym(gl, "glDrawElementsIndirect");
        *(void **) &gen = dlsym(gl, "glGenBuffers");
        *(void **) &bind = dlsym(gl, "glBindBuffer");
        *(void **) &fill = dlsym(gl, "glBufferData");
    }
    if (!base) {
        plain(prim, count, type, at, times);
        return;
    }
    unsigned size = type == 0x1405 ? 4 : type == 0x1403 ? 2 : 1;
    unsigned cmd[5] = {(unsigned) count, (unsigned) times, (unsigned) ((uintptr_t) at / size), (unsigned) base, 0};
    if (!buffer) gen(1, &buffer);
    bind(0x8F3F /* DRAW_INDIRECT */, buffer);
    fill(0x8F3F, sizeof cmd, cmd, 0x88E0 /* STREAM_DRAW */);
    indirect(prim, type, NULL);
    bind(0x8F3F, 0);
}
// A 26.3 escreve em "out vec4 saida[N]" com índice calculado. O OpenGL do PC aceita e o ES não:
// o shader passa a escrever numa lista comum, copiada para as saídas de verdade no fim.
static void (*real_source)(unsigned, int, const char *const *, const int *);
static char *split_outputs(const char *s) {
    const char *line = s;
    while ((line = strstr(line, "\nlayout(location = "))) {
        int at, n, used = 0;
        char name[64];
        if (sscanf(line, "\nlayout(location = %d) out vec4 %63[A-Za-z0-9_][%d];%n", &at, name, &n, &used) == 3 && used && n > 0 && n <= 8) {
            const char *body = strstr(line, "\nvoid main()");
            if (!body) return NULL;
            size_t size = strlen(s) + 4096;
            char *r = malloc(size);
            int p = snprintf(r, size, "%.*s\nvec4 %s[%d];", (int) (line - s), s, name, n);
            for (int i = 0; i < n; i++) p += snprintf(r + p, size - p, "\nlayout(location = %d) out vec4 %s_%d;", at + i, name, i);
            p += snprintf(r + p, size - p, "%.*s\nvoid chaos_main()%s\nvoid main()\n{\n    chaos_main();\n",
                          (int) (body - line - used), line + used, body + strlen("\nvoid main()"));
            for (int i = 0; i < n; i++) p += snprintf(r + p, size - p, "    %s_%d = %s[%d];\n", name, i, name, i);
            snprintf(r + p, size - p, "}\n");
            return r;
        }
        line++;
    }
    return NULL;
}
static void shader_source(unsigned shader, int n, const char *const *parts, const int *sizes) {
    size_t total = 1;
    for (int i = 0; i < n; i++) total += sizes && sizes[i] >= 0 ? (size_t) sizes[i] : strlen(parts[i]);
    char *all = malloc(total), *to = all;
    for (int i = 0; i < n; i++) {
        size_t k = sizes && sizes[i] >= 0 ? (size_t) sizes[i] : strlen(parts[i]);
        memcpy(to, parts[i], k);
        to += k;
    }
    *to = 0;
    char *fixed = split_outputs(all);
    if (fixed) real_source(shader, 1, (const char *const *) &fixed, NULL);
    else real_source(shader, n, parts, sizes);
    free(fixed);
    free(all);
}
// A 26.3 liga e desliga a mistura de cores por saída, o que só existe do OpenGL ES 3.2 em diante.
// Antes disso, vale para todas o que ela pede para a primeira.
static void (*real_enable)(unsigned), (*real_disable)(unsigned);
static void (*real_mask)(unsigned char, unsigned char, unsigned char, unsigned char);
static void enable_at(unsigned what, unsigned i) { if (!i) real_enable(what); }
static void disable_at(unsigned what, unsigned i) { if (!i) real_disable(what); }
static void mask_at(unsigned i, unsigned char r, unsigned char g, unsigned char b, unsigned char a) { if (!i) real_mask(r, g, b, a); }
API void *glfwGetProcAddress(const char *s) {
    static void *(*get)(const char *);
    if (!get && gl) get = (void *(*)(const char *)) dlsym(gl, "glXGetProcAddress");
    void *p = get ? get(s) : NULL;
    if (!p && gl) p = dlsym(gl, s);
    if (p && es_version == 31 && !strcmp(s, "glDrawElementsInstancedBaseVertex")) return (void *) draw_base;
    if (p && es_version < 32) {
        if (!strcmp(s, "glEnablei")) return (*(void **) &real_enable = dlsym(gl, "glEnable")) ? (void *) enable_at : p;
        if (!strcmp(s, "glDisablei")) return (*(void **) &real_disable = dlsym(gl, "glDisable")) ? (void *) disable_at : p;
        if (!strcmp(s, "glColorMaski")) return (*(void **) &real_mask = dlsym(gl, "glColorMask")) ? (void *) mask_at : p;
    }
    if (p && !strcmp(s, "glShaderSource")) {
        *(void **) &real_source = p;
        return (void *) shader_source;
    }
    if (p && !strcmp(s, "glPixelStorei")) {
        real_store = (void (*)(unsigned, int)) p;
        return (void *) pixel_store;
    }
    if (p && !strcmp(s, "glTexSubImage2D")) {
        real_sub2d = (void (*)(unsigned, int, int, int, int, int, unsigned, unsigned, const void *)) p;
        return (void *) tex_sub_2d;
    }
    return p;
}
// A LWJGL procura as funções do OpenGL por aqui
API void *glXGetProcAddress(const char *s) { return glfwGetProcAddress(s); }

#include "sdl.c"

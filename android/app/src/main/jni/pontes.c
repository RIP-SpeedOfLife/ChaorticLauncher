// Gerado por pontes.py. O que a LWJGL 3.4.3 usa e a biblioteca 3.4.1 não tem.
#include <jni.h>
#include <stdint.h>
#include <unistd.h>

#define JNI(r, n) JNIEXPORT r JNICALL Java_org_lwjgl_system_##n

JNI(jshort, JNI_invokeCCJPJC__SZSIJJJJ)(JNIEnv *e, jclass c, jshort a0, jboolean a1, jshort a2, jint a3, jlong a4, jlong a5, jlong a6, jlong f) {
    jshort r = (jshort) ((jshort (*)(jshort, jboolean, jshort, jint, int64_t, uintptr_t, int64_t)) (uintptr_t) f)((jshort) a0, a1, (jshort) a2, a3, (int64_t) a4, (uintptr_t) a5, (int64_t) a6);
    return r;
}
JNI(jshort, JNI_invokeCCCJPJC__SSSZIJJJJ)(JNIEnv *e, jclass c, jshort a0, jshort a1, jshort a2, jboolean a3, jint a4, jlong a5, jlong a6, jlong a7, jlong f) {
    jshort r = (jshort) ((jshort (*)(jshort, jshort, jshort, jboolean, jint, int64_t, uintptr_t, int64_t)) (uintptr_t) f)((jshort) a0, (jshort) a1, (jshort) a2, a3, a4, (int64_t) a5, (uintptr_t) a6, (int64_t) a7);
    return r;
}
JNI(jshort, JNI_invokeCCCJPJC__SSZSIJJJJ)(JNIEnv *e, jclass c, jshort a0, jshort a1, jboolean a2, jshort a3, jint a4, jlong a5, jlong a6, jlong a7, jlong f) {
    jshort r = (jshort) ((jshort (*)(jshort, jshort, jboolean, jshort, jint, int64_t, uintptr_t, int64_t)) (uintptr_t) f)((jshort) a0, (jshort) a1, a2, (jshort) a3, a4, (int64_t) a5, (uintptr_t) a6, (int64_t) a7);
    return r;
}
JNI(jint, JNI_invokeUI__BJ)(JNIEnv *e, jclass c, jbyte a0, jlong f) {
    jint r = (jint) ((jint (*)(jbyte)) (uintptr_t) f)((jbyte) a0);
    return r;
}
JNI(jint, JNI_invokePI__JZZJ)(JNIEnv *e, jclass c, jlong a0, jboolean a1, jboolean a2, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, jboolean, jboolean)) (uintptr_t) f)((uintptr_t) a0, a1, a2);
    return r;
}
JNI(jint, JNI_invokePPI__JZZZJJ)(JNIEnv *e, jclass c, jlong a0, jboolean a1, jboolean a2, jboolean a3, jlong a4, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, jboolean, jboolean, jboolean, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, a1, a2, a3, (uintptr_t) a4);
    return r;
}
JNI(jint, JNI_invokePPI__JJIIIIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jint a3, jint a4, jint a5, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, uintptr_t, jint, jint, jint, jint)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, a3, a4, a5);
    return r;
}
JNI(jint, JNI_invokePPI__JJIFFIIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jfloat a3, jfloat a4, jint a5, jint a6, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, uintptr_t, jint, jfloat, jfloat, jint, jint)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, a3, a4, a5, a6);
    return r;
}
JNI(jint, JNI_invokePPPI__JIJZJJ)(JNIEnv *e, jclass c, jlong a0, jint a1, jlong a2, jboolean a3, jlong a4, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, jint, uintptr_t, jboolean, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, a1, (uintptr_t) a2, a3, (uintptr_t) a4);
    return r;
}
JNI(jint, JNI_invokeCPCUI__SJSBJ)(JNIEnv *e, jclass c, jshort a0, jlong a1, jshort a2, jbyte a3, jlong f) {
    jint r = (jint) ((jint (*)(jshort, uintptr_t, jshort, jbyte)) (uintptr_t) f)((jshort) a0, (uintptr_t) a1, (jshort) a2, (jbyte) a3);
    return r;
}
JNI(jint, JNI_invokePPPNPI__JJJJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlong a3, jlong a4, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, uintptr_t, uintptr_t, long, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, (long) a3, (uintptr_t) a4);
    return r;
}
JNI(jint, JNI_invokePPPPNPI__JJJJJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlong a3, jlong a4, jlong a5, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, uintptr_t, uintptr_t, uintptr_t, long, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, (uintptr_t) a3, (long) a4, (uintptr_t) a5);
    return r;
}
JNI(jlong, JNI_invokeN__IJ)(JNIEnv *e, jclass c, jint a0, jlong f) {
    jlong r = (jlong) ((long (*)(jint)) (uintptr_t) f)(a0);
    return r;
}
JNI(jlong, JNI_invokeNNN__IJJJ)(JNIEnv *e, jclass c, jint a0, jlong a1, jlong a2, jlong f) {
    jlong r = (jlong) ((long (*)(jint, long, long)) (uintptr_t) f)(a0, (long) a1, (long) a2);
    return r;
}
JNI(jlong, JNI_invokePPPPPPPPPP__JJJJJIJJJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlong a3, jlong a4, jint a5, jlong a6, jlong a7, jlong a8, jlong a9, jlong f) {
    jlong r = (jlong) ((uintptr_t (*)(uintptr_t, uintptr_t, uintptr_t, uintptr_t, uintptr_t, jint, uintptr_t, uintptr_t, uintptr_t, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, (uintptr_t) a3, (uintptr_t) a4, a5, (uintptr_t) a6, (uintptr_t) a7, (uintptr_t) a8, (uintptr_t) a9);
    return r;
}
JNI(void, JNI_invokeNV__IJJ)(JNIEnv *e, jclass c, jint a0, jlong a1, jlong f) {
    ((void (*)(jint, long)) (uintptr_t) f)(a0, (long) a1);
}
JNI(void, JNI_invokePV__JFFFFFFJ)(JNIEnv *e, jclass c, jlong a0, jfloat a1, jfloat a2, jfloat a3, jfloat a4, jfloat a5, jfloat a6, jlong f) {
    ((void (*)(uintptr_t, jfloat, jfloat, jfloat, jfloat, jfloat, jfloat)) (uintptr_t) f)((uintptr_t) a0, a1, a2, a3, a4, a5, a6);
}
JNI(void, JNI_invokeJPV__ZJJJ)(JNIEnv *e, jclass c, jboolean a0, jlong a1, jlong a2, jlong f) {
    ((void (*)(jboolean, int64_t, uintptr_t)) (uintptr_t) f)(a0, (int64_t) a1, (uintptr_t) a2);
}
JNI(void, JNI_invokePPV__JJIFFJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jfloat a3, jfloat a4, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, jint, jfloat, jfloat)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, a3, a4);
}
JNI(void, JNI_invokeCSSV__SSSIJ)(JNIEnv *e, jclass c, jshort a0, jshort a1, jshort a2, jint a3, jlong f) {
    ((void (*)(jshort, jshort, jshort, jint)) (uintptr_t) f)((jshort) a0, (jshort) a1, (jshort) a2, a3);
}
JNI(void, JNI_invokePPPV__FJFJJJ)(JNIEnv *e, jclass c, jfloat a0, jlong a1, jfloat a2, jlong a3, jlong a4, jlong f) {
    ((void (*)(jfloat, uintptr_t, jfloat, uintptr_t, uintptr_t)) (uintptr_t) f)(a0, (uintptr_t) a1, a2, (uintptr_t) a3, (uintptr_t) a4);
}
JNI(void, JNI_invokePPPV__JJIJIIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jlong a3, jint a4, jint a5, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, jint, uintptr_t, jint, jint)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, (uintptr_t) a3, a4, a5);
}
JNI(void, JNI_invokePPPV__JIIFFJJJ)(JNIEnv *e, jclass c, jlong a0, jint a1, jint a2, jfloat a3, jfloat a4, jlong a5, jlong a6, jlong f) {
    ((void (*)(uintptr_t, jint, jint, jfloat, jfloat, uintptr_t, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, a1, a2, a3, a4, (uintptr_t) a5, (uintptr_t) a6);
}
JNI(void, JNI_invokePPPV__JJJFFFFFJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jfloat a3, jfloat a4, jfloat a5, jfloat a6, jfloat a7, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, uintptr_t, jfloat, jfloat, jfloat, jfloat, jfloat)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, a3, a4, a5, a6, a7);
}
JNI(void, JNI_invokePPPV__JJIIIIJIZJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jint a3, jint a4, jint a5, jlong a6, jint a7, jboolean a8, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, jint, jint, jint, jint, uintptr_t, jint, jboolean)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, a3, a4, a5, (uintptr_t) a6, a7, a8);
}
JNI(void, JNI_invokePPPV__JJJFFFFFFIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jfloat a3, jfloat a4, jfloat a5, jfloat a6, jfloat a7, jfloat a8, jint a9, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, uintptr_t, jfloat, jfloat, jfloat, jfloat, jfloat, jfloat, jint)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, a3, a4, a5, a6, a7, a8, a9);
}
JNI(void, JNI_invokePPPPV__JJIJIIJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jlong a3, jint a4, jint a5, jlong a6, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, jint, uintptr_t, jint, jint, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, (uintptr_t) a3, a4, a5, (uintptr_t) a6);
}
JNI(void, JNI_invokePPPPV__FFFFFFJJJJJ)(JNIEnv *e, jclass c, jfloat a0, jfloat a1, jfloat a2, jfloat a3, jfloat a4, jfloat a5, jlong a6, jlong a7, jlong a8, jlong a9, jlong f) {
    ((void (*)(jfloat, jfloat, jfloat, jfloat, jfloat, jfloat, uintptr_t, uintptr_t, uintptr_t, uintptr_t)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, (uintptr_t) a6, (uintptr_t) a7, (uintptr_t) a8, (uintptr_t) a9);
}
JNI(void, JNI_invokeCSSCCV__SSSSSJ)(JNIEnv *e, jclass c, jshort a0, jshort a1, jshort a2, jshort a3, jshort a4, jlong f) {
    ((void (*)(jshort, jshort, jshort, jshort, jshort)) (uintptr_t) f)((jshort) a0, (jshort) a1, (jshort) a2, (jshort) a3, (jshort) a4);
}
JNI(void, JNI_invokeCUUCCV__SBBSSJ)(JNIEnv *e, jclass c, jshort a0, jbyte a1, jbyte a2, jshort a3, jshort a4, jlong f) {
    ((void (*)(jshort, jbyte, jbyte, jshort, jshort)) (uintptr_t) f)((jshort) a0, (jbyte) a1, (jbyte) a2, (jshort) a3, (jshort) a4);
}
JNI(void, JNI_invokeUCCCUV__BSSSBIIJ)(JNIEnv *e, jclass c, jbyte a0, jshort a1, jshort a2, jshort a3, jbyte a4, jint a5, jint a6, jlong f) {
    ((void (*)(jbyte, jshort, jshort, jshort, jbyte, jint, jint)) (uintptr_t) f)((jbyte) a0, (jshort) a1, (jshort) a2, (jshort) a3, (jbyte) a4, a5, a6);
}
JNI(void, JNI_invokePUCCCUV__JBSSSBIIJ)(JNIEnv *e, jclass c, jlong a0, jbyte a1, jshort a2, jshort a3, jshort a4, jbyte a5, jint a6, jint a7, jlong f) {
    ((void (*)(uintptr_t, jbyte, jshort, jshort, jshort, jbyte, jint, jint)) (uintptr_t) f)((uintptr_t) a0, (jbyte) a1, (jshort) a2, (jshort) a3, (jshort) a4, (jbyte) a5, a6, a7);
}
JNI(void, JNI_invokeUCCCCUUV__BSSSSBBIJ)(JNIEnv *e, jclass c, jbyte a0, jshort a1, jshort a2, jshort a3, jshort a4, jbyte a5, jbyte a6, jint a7, jlong f) {
    ((void (*)(jbyte, jshort, jshort, jshort, jshort, jbyte, jbyte, jint)) (uintptr_t) f)((jbyte) a0, (jshort) a1, (jshort) a2, (jshort) a3, (jshort) a4, (jbyte) a5, (jbyte) a6, a7);
}
JNI(void, JNI_invokePPPPPPPPV__JJJJJJJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlong a3, jlong a4, jlong a5, jlong a6, jlong a7, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, uintptr_t, uintptr_t, uintptr_t, uintptr_t, uintptr_t, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, (uintptr_t) a3, (uintptr_t) a4, (uintptr_t) a5, (uintptr_t) a6, (uintptr_t) a7);
}
JNI(void, JNI_invokePUCCCCUUV__JBSSSSBBIJ)(JNIEnv *e, jclass c, jlong a0, jbyte a1, jshort a2, jshort a3, jshort a4, jshort a5, jbyte a6, jbyte a7, jint a8, jlong f) {
    ((void (*)(uintptr_t, jbyte, jshort, jshort, jshort, jshort, jbyte, jbyte, jint)) (uintptr_t) f)((uintptr_t) a0, (jbyte) a1, (jshort) a2, (jshort) a3, (jshort) a4, (jshort) a5, (jbyte) a6, (jbyte) a7, a8);
}
JNI(jboolean, JNI_invokePPZ__JJZZZIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jboolean a2, jboolean a3, jboolean a4, jint a5, jlong f) {
    jboolean r = (jboolean) ((jboolean (*)(uintptr_t, uintptr_t, jboolean, jboolean, jboolean, jint)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, a3, a4, a5);
    return r;
}
JNI(jboolean, JNI_invokePPPZ__JJZZZIZJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jboolean a2, jboolean a3, jboolean a4, jint a5, jboolean a6, jlong a7, jlong f) {
    jboolean r = (jboolean) ((jboolean (*)(uintptr_t, uintptr_t, jboolean, jboolean, jboolean, jint, jboolean, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, a3, a4, a5, a6, (uintptr_t) a7);
    return r;
}
JNI(jboolean, JNI_invokePPPPZ__ZJJJJJ)(JNIEnv *e, jclass c, jboolean a0, jlong a1, jlong a2, jlong a3, jlong a4, jlong f) {
    jboolean r = (jboolean) ((jboolean (*)(jboolean, uintptr_t, uintptr_t, uintptr_t, uintptr_t)) (uintptr_t) f)(a0, (uintptr_t) a1, (uintptr_t) a2, (uintptr_t) a3, (uintptr_t) a4);
    return r;
}
JNI(jboolean, JNI_invokePPPPPZ__JJZZZIZJJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jboolean a2, jboolean a3, jboolean a4, jint a5, jboolean a6, jlong a7, jlong a8, jlong a9, jlong f) {
    jboolean r = (jboolean) ((jboolean (*)(uintptr_t, uintptr_t, jboolean, jboolean, jboolean, jint, jboolean, uintptr_t, uintptr_t, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, a3, a4, a5, a6, (uintptr_t) a7, (uintptr_t) a8, (uintptr_t) a9);
    return r;
}
JNI(jboolean, JNI_invokeUUCCUUZ__IBBSSBBJ)(JNIEnv *e, jclass c, jint a0, jbyte a1, jbyte a2, jshort a3, jshort a4, jbyte a5, jbyte a6, jlong f) {
    jboolean r = (jboolean) ((jboolean (*)(jint, jbyte, jbyte, jshort, jshort, jbyte, jbyte)) (uintptr_t) f)(a0, (jbyte) a1, (jbyte) a2, (jshort) a3, (jshort) a4, (jbyte) a5, (jbyte) a6);
    return r;
}
JNI(jint, JNI_callPPI__JDDJJ)(JNIEnv *e, jclass c, jlong a0, jdouble a1, jdouble a2, jlong a3, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, jdouble, jdouble, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, a1, a2, (uintptr_t) a3);
    return r;
}
JNI(jint, JNI_callPPPJI__JJJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlong a3, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, uintptr_t, uintptr_t, int64_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, (int64_t) a3);
    return r;
}
JNI(jint, JNI_callPJPPI__JJJJIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlong a3, jint a4, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, int64_t, uintptr_t, uintptr_t, jint)) (uintptr_t) f)((uintptr_t) a0, (int64_t) a1, (uintptr_t) a2, (uintptr_t) a3, a4);
    return r;
}
JNI(jint, JNI_callPJJPPPI__JJJJJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlong a3, jlong a4, jlong a5, jlong f) {
    jint r = (jint) ((jint (*)(uintptr_t, int64_t, int64_t, uintptr_t, uintptr_t, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (int64_t) a1, (int64_t) a2, (uintptr_t) a3, (uintptr_t) a4, (uintptr_t) a5);
    return r;
}
JNI(void, JNI_callPV__IIDDIIJJ)(JNIEnv *e, jclass c, jint a0, jint a1, jdouble a2, jdouble a3, jint a4, jint a5, jlong a6, jlong f) {
    ((void (*)(jint, jint, jdouble, jdouble, jint, jint, uintptr_t)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, (uintptr_t) a6);
}
JNI(void, JNI_callPV__IIFFIIJJ)(JNIEnv *e, jclass c, jint a0, jint a1, jfloat a2, jfloat a3, jint a4, jint a5, jlong a6, jlong f) {
    ((void (*)(jint, jint, jfloat, jfloat, jint, jint, uintptr_t)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, (uintptr_t) a6);
}
JNI(void, JNI_callPV__IIDDIIDDIIJJ)(JNIEnv *e, jclass c, jint a0, jint a1, jdouble a2, jdouble a3, jint a4, jint a5, jdouble a6, jdouble a7, jint a8, jint a9, jlong a10, jlong f) {
    ((void (*)(jint, jint, jdouble, jdouble, jint, jint, jdouble, jdouble, jint, jint, uintptr_t)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, (uintptr_t) a10);
}
JNI(void, JNI_callPV__IIFFIIFFIIJJ)(JNIEnv *e, jclass c, jint a0, jint a1, jfloat a2, jfloat a3, jint a4, jint a5, jfloat a6, jfloat a7, jint a8, jint a9, jlong a10, jlong f) {
    ((void (*)(jint, jint, jfloat, jfloat, jint, jint, jfloat, jfloat, jint, jint, uintptr_t)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, (uintptr_t) a10);
}
JNI(void, JNI_callPPV__IIIJJIJ)(JNIEnv *e, jclass c, jint a0, jint a1, jint a2, jlong a3, jlong a4, jint a5, jlong f) {
    ((void (*)(jint, jint, jint, uintptr_t, uintptr_t, jint)) (uintptr_t) f)(a0, a1, a2, (uintptr_t) a3, (uintptr_t) a4, a5);
}
JNI(void, JNI_callPPV__JIIJIIJ)(JNIEnv *e, jclass c, jlong a0, jint a1, jint a2, jlong a3, jint a4, jint a5, jlong f) {
    ((void (*)(uintptr_t, jint, jint, uintptr_t, jint, jint)) (uintptr_t) f)((uintptr_t) a0, a1, a2, (uintptr_t) a3, a4, a5);
}
JNI(void, JNI_callPJPV__JJIIJIIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jint a3, jlong a4, jint a5, jint a6, jlong f) {
    ((void (*)(uintptr_t, int64_t, jint, jint, uintptr_t, jint, jint)) (uintptr_t) f)((uintptr_t) a0, (int64_t) a1, a2, a3, (uintptr_t) a4, a5, a6);
}
JNI(void, JNI_callPPJPV__JJIJJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jint a2, jlong a3, jlong a4, jlong f) {
    ((void (*)(uintptr_t, uintptr_t, jint, int64_t, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, a2, (int64_t) a3, (uintptr_t) a4);
}
JNI(jint, JNI_invokeCPCUI__S_3FSBJ)(JNIEnv *e, jclass c, jshort a0, jfloatArray a1, jshort a2, jbyte a3, jlong f) {
    jfloat *p1 = a1 ? (*e)->GetFloatArrayElements(e, a1, NULL) : NULL;
    jint r = (jint) ((jint (*)(jshort, jfloat *, jshort, jbyte)) (uintptr_t) f)((jshort) a0, p1, (jshort) a2, (jbyte) a3);
    if (a1) (*e)->ReleaseFloatArrayElements(e, a1, p1, 0);
    return r;
}
JNI(jint, JNI_invokeCPCUI__S_3ISBJ)(JNIEnv *e, jclass c, jshort a0, jintArray a1, jshort a2, jbyte a3, jlong f) {
    jint *p1 = a1 ? (*e)->GetIntArrayElements(e, a1, NULL) : NULL;
    jint r = (jint) ((jint (*)(jshort, jint *, jshort, jbyte)) (uintptr_t) f)((jshort) a0, p1, (jshort) a2, (jbyte) a3);
    if (a1) (*e)->ReleaseIntArrayElements(e, a1, p1, 0);
    return r;
}
JNI(jint, JNI_invokeCPCUI__S_3SSBJ)(JNIEnv *e, jclass c, jshort a0, jshortArray a1, jshort a2, jbyte a3, jlong f) {
    jshort *p1 = a1 ? (*e)->GetShortArrayElements(e, a1, NULL) : NULL;
    jint r = (jint) ((jint (*)(jshort, jshort *, jshort, jbyte)) (uintptr_t) f)((jshort) a0, p1, (jshort) a2, (jbyte) a3);
    if (a1) (*e)->ReleaseShortArrayElements(e, a1, p1, 0);
    return r;
}
JNI(jint, JNI_callPPJPI__J_3JJJJ)(JNIEnv *e, jclass c, jlong a0, jlongArray a1, jlong a2, jlong a3, jlong f) {
    jlong *p1 = a1 ? (*e)->GetLongArrayElements(e, a1, NULL) : NULL;
    jint r = (jint) ((jint (*)(uintptr_t, jlong *, int64_t, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, p1, (int64_t) a2, (uintptr_t) a3);
    if (a1) (*e)->ReleaseLongArrayElements(e, a1, p1, 0);
    return r;
}
JNI(jint, JNI_callPJPPI__JJ_3IJIJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jintArray a2, jlong a3, jint a4, jlong f) {
    jint *p2 = a2 ? (*e)->GetIntArrayElements(e, a2, NULL) : NULL;
    jint r = (jint) ((jint (*)(uintptr_t, int64_t, jint *, uintptr_t, jint)) (uintptr_t) f)((uintptr_t) a0, (int64_t) a1, p2, (uintptr_t) a3, a4);
    if (a2) (*e)->ReleaseIntArrayElements(e, a2, p2, 0);
    return r;
}
JNI(jint, JNI_callPPPPPI__JIJJ_3IJJ)(JNIEnv *e, jclass c, jlong a0, jint a1, jlong a2, jlong a3, jintArray a4, jlong a5, jlong f) {
    jint *p4 = a4 ? (*e)->GetIntArrayElements(e, a4, NULL) : NULL;
    jint r = (jint) ((jint (*)(uintptr_t, jint, uintptr_t, uintptr_t, jint *, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, a1, (uintptr_t) a2, (uintptr_t) a3, p4, (uintptr_t) a5);
    if (a4) (*e)->ReleaseIntArrayElements(e, a4, p4, 0);
    return r;
}
JNI(jint, JNI_callPJJPPPI__JJJ_3JJ_3IJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jlongArray a3, jlong a4, jintArray a5, jlong f) {
    jlong *p3 = a3 ? (*e)->GetLongArrayElements(e, a3, NULL) : NULL;
    jint *p5 = a5 ? (*e)->GetIntArrayElements(e, a5, NULL) : NULL;
    jint r = (jint) ((jint (*)(uintptr_t, int64_t, int64_t, jlong *, uintptr_t, jint *)) (uintptr_t) f)((uintptr_t) a0, (int64_t) a1, (int64_t) a2, p3, (uintptr_t) a4, p5);
    if (a3) (*e)->ReleaseLongArrayElements(e, a3, p3, 0);
    if (a5) (*e)->ReleaseIntArrayElements(e, a5, p5, 0);
    return r;
}
JNI(jint, JNI_callPPPPPPI__JJJIJ_3IJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jint a3, jlong a4, jintArray a5, jlong a6, jlong f) {
    jint *p5 = a5 ? (*e)->GetIntArrayElements(e, a5, NULL) : NULL;
    jint r = (jint) ((jint (*)(uintptr_t, uintptr_t, uintptr_t, jint, uintptr_t, jint *, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, a3, (uintptr_t) a4, p5, (uintptr_t) a6);
    if (a5) (*e)->ReleaseIntArrayElements(e, a5, p5, 0);
    return r;
}
JNI(jint, JNI_callPPPPPPI__JJJIJ_3JJJ)(JNIEnv *e, jclass c, jlong a0, jlong a1, jlong a2, jint a3, jlong a4, jlongArray a5, jlong a6, jlong f) {
    jlong *p5 = a5 ? (*e)->GetLongArrayElements(e, a5, NULL) : NULL;
    jint r = (jint) ((jint (*)(uintptr_t, uintptr_t, uintptr_t, jint, uintptr_t, jlong *, uintptr_t)) (uintptr_t) f)((uintptr_t) a0, (uintptr_t) a1, (uintptr_t) a2, a3, (uintptr_t) a4, p5, (uintptr_t) a6);
    if (a5) (*e)->ReleaseLongArrayElements(e, a5, p5, 0);
    return r;
}
JNI(jlong, JNI_callPPPPP__J_3JIJ_3IJ)(JNIEnv *e, jclass c, jlong a0, jlongArray a1, jint a2, jlong a3, jintArray a4, jlong f) {
    jlong *p1 = a1 ? (*e)->GetLongArrayElements(e, a1, NULL) : NULL;
    jint *p4 = a4 ? (*e)->GetIntArrayElements(e, a4, NULL) : NULL;
    jlong r = (jlong) ((uintptr_t (*)(uintptr_t, jlong *, jint, uintptr_t, jint *)) (uintptr_t) f)((uintptr_t) a0, p1, a2, (uintptr_t) a3, p4);
    if (a1) (*e)->ReleaseLongArrayElements(e, a1, p1, 0);
    if (a4) (*e)->ReleaseIntArrayElements(e, a4, p4, 0);
    return r;
}
JNI(void, JNI_callPV__IIDDII_3DJ)(JNIEnv *e, jclass c, jint a0, jint a1, jdouble a2, jdouble a3, jint a4, jint a5, jdoubleArray a6, jlong f) {
    jdouble *p6 = a6 ? (*e)->GetDoubleArrayElements(e, a6, NULL) : NULL;
    ((void (*)(jint, jint, jdouble, jdouble, jint, jint, jdouble *)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, p6);
    if (a6) (*e)->ReleaseDoubleArrayElements(e, a6, p6, 0);
}
JNI(void, JNI_callPV__IIFFII_3FJ)(JNIEnv *e, jclass c, jint a0, jint a1, jfloat a2, jfloat a3, jint a4, jint a5, jfloatArray a6, jlong f) {
    jfloat *p6 = a6 ? (*e)->GetFloatArrayElements(e, a6, NULL) : NULL;
    ((void (*)(jint, jint, jfloat, jfloat, jint, jint, jfloat *)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, p6);
    if (a6) (*e)->ReleaseFloatArrayElements(e, a6, p6, 0);
}
JNI(void, JNI_callPV__IIDDIIDDII_3DJ)(JNIEnv *e, jclass c, jint a0, jint a1, jdouble a2, jdouble a3, jint a4, jint a5, jdouble a6, jdouble a7, jint a8, jint a9, jdoubleArray a10, jlong f) {
    jdouble *p10 = a10 ? (*e)->GetDoubleArrayElements(e, a10, NULL) : NULL;
    ((void (*)(jint, jint, jdouble, jdouble, jint, jint, jdouble, jdouble, jint, jint, jdouble *)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, p10);
    if (a10) (*e)->ReleaseDoubleArrayElements(e, a10, p10, 0);
}
JNI(void, JNI_callPV__IIFFIIFFII_3FJ)(JNIEnv *e, jclass c, jint a0, jint a1, jfloat a2, jfloat a3, jint a4, jint a5, jfloat a6, jfloat a7, jint a8, jint a9, jfloatArray a10, jlong f) {
    jfloat *p10 = a10 ? (*e)->GetFloatArrayElements(e, a10, NULL) : NULL;
    ((void (*)(jint, jint, jfloat, jfloat, jint, jint, jfloat, jfloat, jint, jint, jfloat *)) (uintptr_t) f)(a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, p10);
    if (a10) (*e)->ReleaseFloatArrayElements(e, a10, p10, 0);
}
JNI(void, JNI_callPPV__III_3I_3IIJ)(JNIEnv *e, jclass c, jint a0, jint a1, jint a2, jintArray a3, jintArray a4, jint a5, jlong f) {
    jint *p3 = a3 ? (*e)->GetIntArrayElements(e, a3, NULL) : NULL;
    jint *p4 = a4 ? (*e)->GetIntArrayElements(e, a4, NULL) : NULL;
    ((void (*)(jint, jint, jint, jint *, jint *, jint)) (uintptr_t) f)(a0, a1, a2, p3, p4, a5);
    if (a3) (*e)->ReleaseIntArrayElements(e, a3, p3, 0);
    if (a4) (*e)->ReleaseIntArrayElements(e, a4, p4, 0);
}

JNI(jint, MemoryUtil_ngetPageSize)(JNIEnv *e, jclass c) { return (jint) sysconf(_SC_PAGESIZE); }
JNI(jint, MemoryUtil_ngetCacheLineSize)(JNIEnv *e, jclass c) { return 64; }
JNI(void, Upcalls_shutdown)(JNIEnv *e, jclass c) { }

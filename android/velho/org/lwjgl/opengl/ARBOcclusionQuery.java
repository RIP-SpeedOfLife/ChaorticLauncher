package org.lwjgl.opengl;

import java.nio.IntBuffer;

/** O nome antigo (LWJGL 2) de um recurso que hoje mora em GL15. Usado pelo "OpenGL avançado" até a 1.7.10. */
public final class ARBOcclusionQuery {
    public static void glGenQueriesARB(IntBuffer b) { GL15.glGenQueries(b); }
    public static int glGenQueriesARB() { return GL15.glGenQueries(); }
    public static void glDeleteQueriesARB(IntBuffer b) { GL15.glDeleteQueries(b); }
    public static void glDeleteQueriesARB(int q) { GL15.glDeleteQueries(q); }
    public static boolean glIsQueryARB(int q) { return GL15.glIsQuery(q); }
    public static void glBeginQueryARB(int t, int q) { GL15.glBeginQuery(t, q); }
    public static void glEndQueryARB(int t) { GL15.glEndQuery(t); }
    public static int glGetQueryObjectuiARB(int q, int n) { return GL15.glGetQueryObjectui(q, n); }
    public static int glGetQueryObjectiARB(int q, int n) { return GL15.glGetQueryObjecti(q, n); }
    public static void glGetQueryObjectuARB(int q, int n, IntBuffer b) { GL15.glGetQueryObjectuiv(q, n, b); }
    public static void glGetQueryObjectARB(int q, int n, IntBuffer b) { GL15.glGetQueryObjectiv(q, n, b); }
}

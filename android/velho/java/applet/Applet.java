package java.applet;

import java.awt.Panel;
import java.net.URL;

/** O Applet do Java se recusa a existir sem tela de PC. Este só guarda o tamanho e os parâmetros. */
public class Applet extends Panel {
    private transient AppletStub stub;

    public final void setStub(AppletStub s) { stub = s; }
    public boolean isActive() { return stub == null || stub.isActive(); }
    public URL getDocumentBase() { return stub.getDocumentBase(); }
    public URL getCodeBase() { return stub.getCodeBase(); }
    public String getParameter(String n) { return stub.getParameter(n); }
    public AppletContext getAppletContext() { return stub.getAppletContext(); }
    public void showStatus(String s) { }
    public boolean isValidateRoot() { return true; }
    public String getAppletInfo() { return null; }
    public String[][] getParameterInfo() { return null; }
    public void init() { }
    public void start() { }
    public void stop() { }
    public void destroy() { }
}

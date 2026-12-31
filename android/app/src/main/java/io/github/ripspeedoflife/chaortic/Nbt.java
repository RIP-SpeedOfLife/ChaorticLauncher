package io.github.ripspeedoflife.chaortic;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;

/** Uma peça do formato NBT, em que o Minecraft guarda os mundos. O que não é mexido volta igual. */
final class Nbt {
    static final byte END = 0, BYTE = 1, SHORT = 2, INT = 3, LONG = 4, FLOAT = 5, DOUBLE = 6, BYTES = 7, STRING = 8,
            LIST = 9, COMPOUND = 10, INTS = 11, LONGS = 12;
    final byte type;
    Object value;
    byte elem;                                          // tipo dos itens, quando é lista

    Nbt(byte type, Object value) {
        this.type = type;
        this.value = value;
    }

    static Nbt compound() {
        return new Nbt(COMPOUND, new LinkedHashMap<String, Nbt>());
    }

    static Nbt list(byte elem) {
        Nbt l = new Nbt(LIST, new ArrayList<Nbt>());
        l.elem = elem;
        return l;
    }

    static Nbt number(byte type, double v) {
        Nbt n = new Nbt(type, null);
        n.set(v);
        return n;
    }

    static Nbt string(String s) {
        return new Nbt(STRING, s);
    }

    @SuppressWarnings("unchecked")
    Map<String, Nbt> map() {
        return (Map<String, Nbt>) value;
    }

    @SuppressWarnings("unchecked")
    List<Nbt> items() {
        return (List<Nbt>) value;
    }

    /** Filho de um compound, ou null se não houver. */
    Nbt get(String key) {
        return type == COMPOUND ? map().get(key) : null;
    }

    Nbt at(String... path) {
        Nbt n = this;
        for (String k : path) if (n != null) n = n.get(k);
        return n;
    }

    void put(String key, Nbt v) {
        map().put(key, v);
    }

    boolean isNumber() {
        return type >= BYTE && type <= DOUBLE;
    }

    double number() {
        return ((Number) value).doubleValue();
    }

    long whole() {
        return ((Number) value).longValue();
    }

    /** Muda o número sem mudar o tipo; o que não couber vira o limite do tipo. */
    void set(double v) {
        switch (type) {
            case BYTE -> value = (byte) Math.max(Byte.MIN_VALUE, Math.min(Byte.MAX_VALUE, (long) v));
            case SHORT -> value = (short) Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, (long) v));
            case INT -> value = (int) Math.max(Integer.MIN_VALUE, Math.min(Integer.MAX_VALUE, (long) v));
            case LONG -> value = (long) v;
            case FLOAT -> value = (float) v;
            case DOUBLE -> value = v;
            default -> throw new IllegalStateException("NBT " + type);
        }
    }

    // ---------- ler ----------
    /** Arquivo aberto, com o que é preciso para gravar do mesmo jeito. */
    static final class Doc {
        final File file;
        String name = "";
        boolean gzip;
        Nbt root;

        Doc(File file) {
            this.file = file;
        }

        void save() throws IOException {
            ByteArrayOutputStream raw = new ByteArrayOutputStream();
            try (DataOutputStream o = new DataOutputStream(gzip ? new GZIPOutputStream(raw) : raw)) {
                o.writeByte(COMPOUND);
                o.writeUTF(name);
                write(o, root);
            }
            byte[] b = raw.toByteArray();
            parse(new Doc(file), b);                    // confere se dá para ler de volta antes de trocar
            File tmp = new File(file.getPath() + ".tmp");
            try (FileOutputStream o = new FileOutputStream(tmp)) {
                o.write(b);
                o.getFD().sync();
            }
            if (!tmp.renameTo(file)) {
                tmp.delete();
                throw new IOException(file.getName());
            }
        }
    }

    static Doc load(File f) throws IOException {
        if (f.length() > 64L << 20) throw new IOException(f.getName() + " > 64 MB");
        ByteArrayOutputStream raw = new ByteArrayOutputStream((int) f.length());
        try (InputStream in = new FileInputStream(f)) {
            byte[] b = new byte[16384];
            for (int r; (r = in.read(b)) > 0; ) raw.write(b, 0, r);
        }
        Doc d = new Doc(f);
        parse(d, raw.toByteArray());
        return d;
    }

    private static void parse(Doc d, byte[] b) throws IOException {
        d.gzip = b.length > 1 && b[0] == 0x1f && b[1] == (byte) 0x8b;
        InputStream in = new ByteArrayInputStream(b);
        try (DataInputStream i = new DataInputStream(new java.io.BufferedInputStream(d.gzip ? new GZIPInputStream(in) : in))) {
            if (i.readByte() != COMPOUND) throw new IOException("NBT: " + d.file.getName());
            d.name = i.readUTF();
            d.root = read(i, COMPOUND, 0);
        }
    }

    static Nbt read(DataInputStream i, byte type, int depth) throws IOException {
        if (depth > 512) throw new IOException("NBT: fundo demais");
        switch (type) {
            case BYTE:
                return new Nbt(type, i.readByte());
            case SHORT:
                return new Nbt(type, i.readShort());
            case INT:
                return new Nbt(type, i.readInt());
            case LONG:
                return new Nbt(type, i.readLong());
            case FLOAT:
                return new Nbt(type, i.readFloat());
            case DOUBLE:
                return new Nbt(type, i.readDouble());
            case STRING:
                return new Nbt(type, i.readUTF());
            case BYTES: {
                byte[] a = new byte[size(i, 1)];
                i.readFully(a);
                return new Nbt(type, a);
            }
            case INTS: {
                int[] a = new int[size(i, 4)];
                for (int k = 0; k < a.length; k++) a[k] = i.readInt();
                return new Nbt(type, a);
            }
            case LONGS: {
                long[] a = new long[size(i, 8)];
                for (int k = 0; k < a.length; k++) a[k] = i.readLong();
                return new Nbt(type, a);
            }
            case LIST: {
                byte e = i.readByte();
                int n = i.readInt();
                if (n > 0 && e == END || n > 16 << 20) throw new IOException("NBT: lista");
                Nbt l = list(e);
                for (int k = 0; k < n; k++) l.items().add(read(i, e, depth + 1));
                return l;
            }
            case COMPOUND: {
                Nbt c = compound();
                for (byte t; (t = i.readByte()) != END; ) {
                    String name = i.readUTF();
                    c.put(name, read(i, t, depth + 1));
                }
                return c;
            }
            default:
                throw new IOException("NBT: tipo " + type);
        }
    }

    private static int size(DataInputStream i, int each) throws IOException {
        int n = i.readInt();
        if (n < 0 || (long) n * each > 64L << 20) throw new IOException("NBT: tamanho " + n);
        return n;
    }

    // ---------- gravar ----------
    static void write(DataOutputStream o, Nbt n) throws IOException {
        switch (n.type) {
            case BYTE -> o.writeByte((Byte) n.value);
            case SHORT -> o.writeShort((Short) n.value);
            case INT -> o.writeInt((Integer) n.value);
            case LONG -> o.writeLong((Long) n.value);
            case FLOAT -> o.writeFloat((Float) n.value);
            case DOUBLE -> o.writeDouble((Double) n.value);
            case STRING -> o.writeUTF((String) n.value);
            case BYTES -> {
                byte[] a = (byte[]) n.value;
                o.writeInt(a.length);
                o.write(a);
            }
            case INTS -> {
                int[] a = (int[]) n.value;
                o.writeInt(a.length);
                for (int x : a) o.writeInt(x);
            }
            case LONGS -> {
                long[] a = (long[]) n.value;
                o.writeInt(a.length);
                for (long x : a) o.writeLong(x);
            }
            case LIST -> {
                List<Nbt> l = n.items();
                o.writeByte(l.isEmpty() ? n.elem : l.get(0).type);
                o.writeInt(l.size());
                for (Nbt x : l) write(o, x);
            }
            case COMPOUND -> {
                for (Map.Entry<String, Nbt> e : n.map().entrySet()) {
                    o.writeByte(e.getValue().type);
                    o.writeUTF(e.getKey());
                    write(o, e.getValue());
                }
                o.writeByte(END);
            }
            default -> throw new IOException("NBT: tipo " + n.type);
        }
    }
}

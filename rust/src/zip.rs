//! Os metodos nativos de Inflater e Deflater: os do Java 8 e os do Java 11 em diante (o 16, 17, 21 e
//! 25 usam os mesmos). Cada um faz o que o original em C faz, com os mesmos erros.
use crate::java::*;
use libz_rs_sys as z;
use std::ffi::{c_char, c_int, c_void};
use std::sync::OnceLock;

type F = *const ();
pub const INFLATER: &[(&str, F)] = &[
    ("init", i_init as F), ("setDictionary", i_dict as F), ("setDictionaryBuffer", i_dict_buf as F),
    ("inflateBytes", i_java8 as F), ("inflateBytesBytes", i_bb as F), ("inflateBytesBuffer", i_bd as F),
    ("inflateBufferBytes", i_db as F), ("inflateBufferBuffer", i_dd as F), ("getAdler", adler as F),
    ("reset", i_reset as F), ("end", i_end as F),
];
pub const DEFLATER: &[(&str, F)] = &[
    ("init", d_init as F), ("setDictionary", d_dict as F), ("setDictionaryBuffer", d_dict_buf as F),
    ("deflateBytes", d_java8 as F), ("deflateBytesBytes", d_bb as F), ("deflateBytesBuffer", d_bd as F),
    ("deflateBufferBytes", d_db as F), ("deflateBufferBuffer", d_dd as F), ("getAdler", adler as F),
    ("reset", d_reset as F), ("end", d_end as F),
];

const INF: &[u8] = b"java/util/zip/Inflater\0";
const DEF: &[u8] = b"java/util/zip/Deflater\0";
const FORMAT: &[u8] = b"java/util/zip/DataFormatException\0";
const MEMORY: &[u8] = b"java/lang/OutOfMemoryError\0";
const INTERNAL: &[u8] = b"java/lang/InternalError\0";
const ARGUMENT: &[u8] = b"java/lang/IllegalArgumentException\0";

unsafe fn st<'a>(addr: i64) -> &'a mut z::z_stream {
    &mut *(addr as *mut z::z_stream)
}
unsafe fn fail(e: *mut Env, code: c_int, msg: *const c_char) {
    match code {
        z::Z_MEM_ERROR => throw(e, MEMORY, std::ptr::null()),
        z::Z_DATA_ERROR => throw(e, FORMAT, msg),
        _ => throw(e, INTERNAL, if msg.is_null() { c"erro no zlib-rs".as_ptr() } else { msg }),
    }
}
unsafe fn open(e: *mut Env, start: impl Fn(*mut z::z_stream) -> c_int) -> i64 {
    let s = Box::into_raw(Box::new(std::mem::zeroed::<z::z_stream>()));
    let r = start(s);
    if r == z::Z_OK {
        return s as i64;
    }
    fail(e, r, (*s).msg);
    drop(Box::from_raw(s));
    0
}
const SIZE: c_int = std::mem::size_of::<z::z_stream>() as c_int;

unsafe extern "system" fn adler(_e: *mut Env, _c: Obj, a: i64) -> i32 {
    st(a).adler as i32
}

// ---------------------------------------------------------------- dicionario
unsafe fn with(e: *mut Env, b: Obj, off: i32, len: i32, f: impl Fn(*const u8, u32) -> c_int) {
    let r = match Bytes::open(e, b, false) {
        Some(b) => f(b.ptr.add(off as usize), len as u32),
        None => return no_array(e),
    };
    dict_result(e, r);
}
unsafe fn dict_result(e: *mut Env, r: c_int) {
    match r {
        z::Z_OK => {}
        z::Z_STREAM_ERROR | z::Z_DATA_ERROR => throw(e, ARGUMENT, std::ptr::null()),
        r => fail(e, r, std::ptr::null()),
    }
}
unsafe fn no_array(e: *mut Env) {
    if !exception(e) {
        throw(e, MEMORY, std::ptr::null());
    }
}
unsafe extern "system" fn i_dict(e: *mut Env, _c: Obj, a: i64, b: Obj, off: i32, len: i32) {
    with(e, b, off, len, |p, n| z::inflateSetDictionary(st(a), p, n))
}
unsafe extern "system" fn d_dict(e: *mut Env, _c: Obj, a: i64, b: Obj, off: i32, len: i32) {
    with(e, b, off, len, |p, n| z::deflateSetDictionary(st(a), p, n))
}
unsafe extern "system" fn i_dict_buf(e: *mut Env, _c: Obj, a: i64, b: i64, len: i32) {
    dict_result(e, z::inflateSetDictionary(st(a), b as *const u8, len as u32))
}
unsafe extern "system" fn d_dict_buf(e: *mut Env, _c: Obj, a: i64, b: i64, len: i32) {
    dict_result(e, z::deflateSetDictionary(st(a), b as *const u8, len as u32))
}

// ---------------------------------------------------------------- abrir, recomecar e fechar
unsafe extern "system" fn i_init(e: *mut Env, _c: Obj, nowrap: u8) -> i64 {
    open(e, |s| z::inflateInit2_(s, if nowrap != 0 { -15 } else { 15 }, z::zlibVersion(), SIZE))
}
unsafe extern "system" fn d_init(e: *mut Env, _c: Obj, level: i32, strategy: i32, nowrap: u8) -> i64 {
    open(e, |s| z::deflateInit2_(s, level, z::Z_DEFLATED, if nowrap != 0 { -15 } else { 15 }, 8, strategy,
                                 z::zlibVersion(), SIZE))
}
unsafe extern "system" fn i_reset(e: *mut Env, _c: Obj, a: i64) {
    if z::inflateReset(st(a)) != z::Z_OK {
        throw(e, INTERNAL, std::ptr::null());
    }
}
unsafe extern "system" fn d_reset(e: *mut Env, _c: Obj, a: i64) {
    if z::deflateReset(st(a)) != z::Z_OK {
        throw(e, INTERNAL, std::ptr::null());
    }
}
unsafe extern "system" fn i_end(_e: *mut Env, _c: Obj, a: i64) {
    z::inflateEnd(st(a));
    drop(Box::from_raw(a as *mut z::z_stream));
}
unsafe extern "system" fn d_end(_e: *mut Env, _c: Obj, a: i64) {
    z::deflateEnd(st(a)); // Z_DATA_ERROR aqui so quer dizer "fechou antes de terminar"
    drop(Box::from_raw(a as *mut z::z_stream));
}

// ---------------------------------------------------------------- trabalhar
unsafe fn aim(s: &mut z::z_stream, i: *const u8, il: i32, o: *mut u8, ol: i32) {
    s.next_in = i;
    s.avail_in = il as u32;
    s.next_out = o;
    s.avail_out = ol as u32;
}
unsafe fn unaim(s: &mut z::z_stream) {
    s.next_in = std::ptr::null();
    s.next_out = std::ptr::null_mut();
}
unsafe fn inflate(a: i64, i: *const u8, il: i32, o: *mut u8, ol: i32) -> c_int {
    let s = st(a);
    aim(s, i, il, o, ol);
    let r = z::inflate(s, z::Z_SYNC_FLUSH);
    unaim(s);
    r
}
/// params do Java: bit 0 = mudar nivel/estrategia, 1-2 = estrategia, 3 em diante = nivel
unsafe fn deflate(a: i64, i: *const u8, il: i32, o: *mut u8, ol: i32, flush: i32, params: i32) -> c_int {
    let s = st(a);
    aim(s, i, il, o, ol);
    let r = if params & 1 != 0 {
        z::deflateParams(s, params >> 3, (params >> 1) & 3)
    } else {
        z::deflate(s, flush)
    };
    unaim(s);
    r
}
fn pack(used: i64, made: i64, b62: bool, b63: bool) -> i64 {
    used | made << 31 | (b62 as i64) << 62 | (b63 as i64) << 63
}

unsafe fn i_result(e: *mut Env, this: Obj, a: i64, il: i32, ol: i32, r: c_int) -> i64 {
    let s = st(a);
    let (used, made) = (il as i64 - s.avail_in as i64, ol as i64 - s.avail_out as i64);
    match r {
        z::Z_BUF_ERROR => 0,
        z::Z_OK => pack(used, made, false, false),
        z::Z_STREAM_END => pack(used, made, true, false),
        z::Z_NEED_DICT => pack(used, made, false, true),
        z::Z_DATA_ERROR => {
            static IDS: OnceLock<[usize; 2]> = OnceLock::new();
            let id = IDS.get_or_init(|| [field(e, INF, b"inputConsumed\0", b"I\0"), field(e, INF, b"outputConsumed\0", b"I\0")]);
            set_int(e, this, id[0], used as i32);
            set_int(e, this, id[1], made as i32);
            fail(e, r, s.msg);
            0
        }
        _ => {
            fail(e, r, s.msg);
            0
        }
    }
}
unsafe fn d_result(e: *mut Env, a: i64, il: i32, ol: i32, params: i32, r: c_int) -> i64 {
    let s = st(a);
    let (used, made) = (il as i64 - s.avail_in as i64, ol as i64 - s.avail_out as i64);
    match r {
        z::Z_OK => pack(used, made, false, false),
        z::Z_STREAM_END if params & 1 == 0 => pack(used, made, true, false),
        z::Z_BUF_ERROR => pack(used, made, false, params & 1 != 0),
        _ => {
            fail(e, r, s.msg);
            0
        }
    }
}

/// Abre os byte[] (None = o endereco direto de um ByteBuffer) e devolve o codigo do zlib.
unsafe fn arrays(e: *mut Env, i: (Obj, i64), o: (Obj, i64), f: impl Fn(*const u8, *mut u8) -> c_int) -> Option<c_int> {
    let input = if i.0.is_null() { None } else { Some(Bytes::open(e, i.0, false)) };
    if let Some(None) = input {
        no_array(e);
        return None;
    }
    let output = if o.0.is_null() { None } else { Some(Bytes::open(e, o.0, true)) };
    if let Some(None) = output {
        drop(input);
        no_array(e);
        return None;
    }
    let ip = input.as_ref().map_or(i.1 as *const u8, |b| b.as_ref().unwrap().ptr.add(i.1 as usize));
    let op = output.as_ref().map_or(o.1 as *mut u8, |b| b.as_ref().unwrap().ptr.add(o.1 as usize));
    Some(f(ip, op))
}
const NO: Obj = std::ptr::null_mut::<c_void>();

unsafe fn i_run(e: *mut Env, t: Obj, a: i64, i: (Obj, i64), il: i32, o: (Obj, i64), ol: i32) -> i64 {
    match arrays(e, i, o, |i, o| inflate(a, i, il, o, ol)) {
        Some(r) => i_result(e, t, a, il, ol, r),
        None => 0,
    }
}
unsafe extern "system" fn i_bb(e: *mut Env, t: Obj, a: i64, i: Obj, io: i32, il: i32, o: Obj, oo: i32, ol: i32) -> i64 {
    i_run(e, t, a, (i, io as i64), il, (o, oo as i64), ol)
}
unsafe extern "system" fn i_bd(e: *mut Env, t: Obj, a: i64, i: Obj, io: i32, il: i32, o: i64, ol: i32) -> i64 {
    i_run(e, t, a, (i, io as i64), il, (NO, o), ol)
}
unsafe extern "system" fn i_db(e: *mut Env, t: Obj, a: i64, i: i64, il: i32, o: Obj, oo: i32, ol: i32) -> i64 {
    i_run(e, t, a, (NO, i), il, (o, oo as i64), ol)
}
unsafe extern "system" fn i_dd(e: *mut Env, t: Obj, a: i64, i: i64, il: i32, o: i64, ol: i32) -> i64 {
    i_run(e, t, a, (NO, i), il, (NO, o), ol)
}

unsafe fn d_run(e: *mut Env, a: i64, i: (Obj, i64), il: i32, o: (Obj, i64), ol: i32, flush: i32, params: i32) -> i64 {
    match arrays(e, i, o, |i, o| deflate(a, i, il, o, ol, flush, params)) {
        Some(r) => d_result(e, a, il, ol, params, r),
        None => 0,
    }
}
unsafe extern "system" fn d_bb(e: *mut Env, _t: Obj, a: i64, i: Obj, io: i32, il: i32, o: Obj, oo: i32, ol: i32, f: i32, p: i32) -> i64 {
    d_run(e, a, (i, io as i64), il, (o, oo as i64), ol, f, p)
}
unsafe extern "system" fn d_bd(e: *mut Env, _t: Obj, a: i64, i: Obj, io: i32, il: i32, o: i64, ol: i32, f: i32, p: i32) -> i64 {
    d_run(e, a, (i, io as i64), il, (NO, o), ol, f, p)
}
unsafe extern "system" fn d_db(e: *mut Env, _t: Obj, a: i64, i: i64, il: i32, o: Obj, oo: i32, ol: i32, f: i32, p: i32) -> i64 {
    d_run(e, a, (NO, i), il, (o, oo as i64), ol, f, p)
}
unsafe extern "system" fn d_dd(e: *mut Env, _t: Obj, a: i64, i: i64, il: i32, o: i64, ol: i32, f: i32, p: i32) -> i64 {
    d_run(e, a, (NO, i), il, (NO, o), ol, f, p)
}

// ---------------------------------------------------------------- Java 8: o estado fica em campos do objeto
struct Inf8 { buf: usize, off: usize, len: usize, finished: usize, need_dict: usize }
struct Def8 { buf: usize, off: usize, len: usize, finished: usize, finish: usize, set: usize, level: usize, strategy: usize }

unsafe extern "system" fn i_java8(e: *mut Env, t: Obj, a: i64, o: Obj, oo: i32, ol: i32) -> i32 {
    static IDS: OnceLock<Inf8> = OnceLock::new();
    let f = IDS.get_or_init(|| Inf8 {
        buf: field(e, INF, b"buf\0", b"[B\0"), off: field(e, INF, b"off\0", b"I\0"), len: field(e, INF, b"len\0", b"I\0"),
        finished: field(e, INF, b"finished\0", b"Z\0"), need_dict: field(e, INF, b"needDict\0", b"Z\0"),
    });
    let (buf, off, len) = (get_obj(e, t, f.buf), get_int(e, t, f.off), get_int(e, t, f.len));
    let Some(r) = arrays(e, (buf, off as i64), (o, oo as i64), |i, o| inflate(a, i, len, o, ol)) else { return 0 };
    let s = st(a);
    match r {
        z::Z_OK | z::Z_STREAM_END | z::Z_NEED_DICT => {
            set_int(e, t, f.off, off + len - s.avail_in as i32);
            set_int(e, t, f.len, s.avail_in as i32);
            match r {
                z::Z_STREAM_END => set_bool(e, t, f.finished, true),
                z::Z_NEED_DICT => {
                    set_bool(e, t, f.need_dict, true);
                    return 0;
                }
                _ => {}
            }
            ol - s.avail_out as i32
        }
        z::Z_BUF_ERROR => 0,
        _ => {
            fail(e, r, s.msg);
            0
        }
    }
}
unsafe extern "system" fn d_java8(e: *mut Env, t: Obj, a: i64, o: Obj, oo: i32, ol: i32, flush: i32) -> i32 {
    static IDS: OnceLock<Def8> = OnceLock::new();
    let f = IDS.get_or_init(|| Def8 {
        buf: field(e, DEF, b"buf\0", b"[B\0"), off: field(e, DEF, b"off\0", b"I\0"), len: field(e, DEF, b"len\0", b"I\0"),
        finished: field(e, DEF, b"finished\0", b"Z\0"), finish: field(e, DEF, b"finish\0", b"Z\0"),
        set: field(e, DEF, b"setParams\0", b"Z\0"), level: field(e, DEF, b"level\0", b"I\0"),
        strategy: field(e, DEF, b"strategy\0", b"I\0"),
    });
    let (buf, off, len) = (get_obj(e, t, f.buf), get_int(e, t, f.off), get_int(e, t, f.len));
    let params = if get_bool(e, t, f.set) { 1 | get_int(e, t, f.strategy) << 1 | get_int(e, t, f.level) << 3 } else { 0 };
    let flush = if get_bool(e, t, f.finish) { z::Z_FINISH } else { flush };
    let Some(r) = arrays(e, (buf, off as i64), (o, oo as i64), |i, o| deflate(a, i, len, o, ol, flush, params)) else { return 0 };
    let s = st(a);
    match r {
        z::Z_OK | z::Z_STREAM_END | z::Z_BUF_ERROR => {
            if params != 0 {
                set_bool(e, t, f.set, r == z::Z_BUF_ERROR);
            } else if r == z::Z_STREAM_END {
                set_bool(e, t, f.finished, true);
            }
            set_int(e, t, f.off, off + len - s.avail_in as i32);
            set_int(e, t, f.len, s.avail_in as i32);
            ol - s.avail_out as i32
        }
        _ => {
            fail(e, r, s.msg);
            0
        }
    }
}

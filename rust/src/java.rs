//! O pouco do JNI que usamos, pela posicao na tabela de <jni.h> (a mesma do Java 8 ao mais novo).
use std::ffi::{c_char, c_void};

/// JNIEnv, JavaVM e jvmtiEnv tem o mesmo formato: um ponteiro para uma tabela de funcoes.
#[repr(C)]
pub struct Env(pub *const *const c_void);
pub type Obj = *mut c_void;

pub unsafe fn func<F: Copy>(env: *mut Env, index: usize) -> F {
    std::mem::transmute_copy(&*(*env).0.add(index))
}

pub unsafe fn delete_local(e: *mut Env, o: Obj) {
    func::<extern "system" fn(*mut Env, Obj)>(e, 23)(e, o)
}
pub unsafe fn throw(e: *mut Env, class: &[u8], text: *const c_char) {
    let c = func::<extern "system" fn(*mut Env, *const c_char) -> Obj>(e, 6)(e, class.as_ptr().cast());
    if !c.is_null() {
        func::<extern "system" fn(*mut Env, Obj, *const c_char) -> i32>(e, 14)(e, c, text);
    }
}
pub unsafe fn exception(e: *mut Env) -> bool {
    func::<extern "system" fn(*mut Env) -> u8>(e, 228)(e) != 0
}
/// Campo da propria classe do Java, mesmo se o objeto for de uma classe filha.
pub unsafe fn field(e: *mut Env, class: &[u8], name: &[u8], sig: &[u8]) -> usize {
    let c = func::<extern "system" fn(*mut Env, *const c_char) -> Obj>(e, 6)(e, class.as_ptr().cast());
    if c.is_null() {
        return 0;
    }
    let id = func::<extern "system" fn(*mut Env, Obj, *const c_char, *const c_char) -> usize>(e, 94)(
        e, c, name.as_ptr().cast(), sig.as_ptr().cast());
    delete_local(e, c);
    id
}
pub unsafe fn get_obj(e: *mut Env, o: Obj, f: usize) -> Obj {
    func::<extern "system" fn(*mut Env, Obj, usize) -> Obj>(e, 95)(e, o, f)
}
pub unsafe fn get_bool(e: *mut Env, o: Obj, f: usize) -> bool {
    func::<extern "system" fn(*mut Env, Obj, usize) -> u8>(e, 96)(e, o, f) != 0
}
pub unsafe fn get_int(e: *mut Env, o: Obj, f: usize) -> i32 {
    func::<extern "system" fn(*mut Env, Obj, usize) -> i32>(e, 100)(e, o, f)
}
pub unsafe fn set_bool(e: *mut Env, o: Obj, f: usize, v: bool) {
    // no JNI um jboolean vai como int na lista de argumentos
    func::<extern "system" fn(*mut Env, Obj, usize, u8)>(e, 105)(e, o, f, v as u8)
}
pub unsafe fn set_int(e: *mut Env, o: Obj, f: usize, v: i32) {
    func::<extern "system" fn(*mut Env, Obj, usize, i32)>(e, 109)(e, o, f, v)
}

/// Os bytes de um byte[] do Java sem copiar. Entre abrir e soltar nao pode chamar mais nada do JNI.
pub struct Bytes {
    env: *mut Env,
    array: Obj,
    pub ptr: *mut u8,
    write: bool,
}
impl Bytes {
    pub unsafe fn open(env: *mut Env, array: Obj, write: bool) -> Option<Bytes> {
        let ptr = func::<extern "system" fn(*mut Env, Obj, *mut u8) -> *mut u8>(env, 222)(env, array, std::ptr::null_mut());
        (!ptr.is_null()).then_some(Bytes { env, array, ptr, write })
    }
}
impl Drop for Bytes {
    fn drop(&mut self) {
        unsafe {
            func::<extern "system" fn(*mut Env, Obj, *mut u8, i32)>(self.env, 223)(
                self.env, self.array, self.ptr, if self.write { 0 } else { 2 })
        }
    }
}

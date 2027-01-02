//! Chaortic Rust: o Java usa o zlib (em C) para abrir os .jar, ler e salvar o mundo e falar com
//! servidores. Aqui os metodos nativos de java.util.zip.Inflater e Deflater passam para o zlib-rs.
//! Nao toca em nenhuma classe do Minecraft, por isso serve para qualquer versao e com mods.
//!
//! Uso: java -agentpath:<chaortic_rust.dll|libchaortic_rust.so|.dylib> ...
//! O JVMTI avisa quando o Java liga um metodo nativo; nessa hora entregamos o nosso no lugar.
#![allow(non_snake_case, clippy::missing_safety_doc, clippy::too_many_arguments)]

mod java;
mod zip;

use java::*;
use std::ffi::{c_char, c_void, CStr};
use std::ptr::null_mut;
use std::sync::atomic::{AtomicBool, Ordering::SeqCst};

// numeros de <jvmti.h>: a funcao N da especificacao fica na posicao N-1 da tabela
const SET_EVENT_NOTIFICATION_MODE: usize = 1;
const DEALLOCATE: usize = 46;
const GET_CLASS_SIGNATURE: usize = 47;
const GET_METHOD_NAME: usize = 63;
const GET_METHOD_DECLARING_CLASS: usize = 64;
const SET_EVENT_CALLBACKS: usize = 121;
const ADD_CAPABILITIES: usize = 141;
const EVENT_NATIVE_METHOD_BIND: i32 = 67;
const CAN_GENERATE_NATIVE_METHOD_BIND: u32 = 30;

static INFLATER: AtomicBool = AtomicBool::new(false);
static DEFLATER: AtomicBool = AtomicBool::new(false);

#[no_mangle]
pub unsafe extern "system" fn Agent_OnLoad(vm: *mut Env, _options: *mut c_char, _r: *mut c_void) -> i32 {
    let mut ti: *mut Env = null_mut();
    let get_env: extern "system" fn(*mut Env, *mut *mut Env, i32) -> i32 = func(vm, 6);
    if get_env(vm, &mut ti, 0x3001_0000) != 0 || ti.is_null() {
        return 0; // sem JVMTI o jogo abre igual, so que com o zlib do Java
    }
    let mut caps = [0u32; 4];
    caps[0] = 1 << CAN_GENERATE_NATIVE_METHOD_BIND;
    let add: extern "system" fn(*mut Env, *const u32) -> i32 = func(ti, ADD_CAPABILITIES);
    if add(ti, caps.as_ptr()) != 0 {
        return 0;
    }
    let mut calls = [null_mut::<c_void>(); 40];
    calls[(EVENT_NATIVE_METHOD_BIND - 50) as usize] = on_bind as *mut c_void;
    let set: extern "system" fn(*mut Env, *const *mut c_void, i32) -> i32 = func(ti, SET_EVENT_CALLBACKS);
    let mode: extern "system" fn(*mut Env, i32, i32, *mut c_void) -> i32 = func(ti, SET_EVENT_NOTIFICATION_MODE);
    if set(ti, calls.as_ptr(), std::mem::size_of_val(&calls) as i32) == 0 {
        mode(ti, 1, EVENT_NATIVE_METHOD_BIND, null_mut());
    }
    0
}

unsafe extern "system" fn on_bind(
    ti: *mut Env, jni: *mut Env, _thread: *mut c_void, method: *mut c_void, _address: *mut c_void,
    replace: *mut *mut c_void,
) {
    let free: extern "system" fn(*mut Env, *mut c_char) -> i32 = func(ti, DEALLOCATE);
    let declaring: extern "system" fn(*mut Env, *mut c_void, *mut Obj) -> i32 = func(ti, GET_METHOD_DECLARING_CLASS);
    let class_sig: extern "system" fn(*mut Env, Obj, *mut *mut c_char, *mut *mut c_char) -> i32 =
        func(ti, GET_CLASS_SIGNATURE);
    let method_name: extern "system" fn(*mut Env, *mut c_void, *mut *mut c_char, *mut *mut c_char, *mut *mut c_char) -> i32 =
        func(ti, GET_METHOD_NAME);

    let (mut class, mut sig, mut name) = (null_mut(), null_mut(), null_mut());
    if declaring(ti, method, &mut class) != 0 {
        return;
    }
    if class_sig(ti, class, &mut sig, null_mut()) == 0 {
        let table = match CStr::from_ptr(sig).to_bytes() {
            b"Ljava/util/zip/Inflater;" => Some((&INFLATER, zip::INFLATER)),
            b"Ljava/util/zip/Deflater;" => Some((&DEFLATER, zip::DEFLATER)),
            _ => None,
        };
        free(ti, sig);
        if let Some((ours, table)) = table {
            if method_name(ti, method, &mut name, null_mut(), null_mut()) == 0 {
                let name_bytes = CStr::from_ptr(name).to_bytes();
                if let Some((_, f)) = table.iter().find(|(n, _)| n.as_bytes() == name_bytes) {
                    // tudo ou nada: quem abre (init) e quem decide se o resto tambem e nosso
                    if name_bytes == b"init" {
                        ours.store(true, SeqCst);
                    }
                    if ours.load(SeqCst) {
                        *replace = *f as *mut c_void;
                    }
                }
                free(ti, name);
            }
        }
    }
    if !jni.is_null() {
        delete_local(jni, class);
    }
}

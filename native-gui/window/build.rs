//! Tauri build script: generates the context from `tauri.conf.json`.
//!
//! Required by Tauri v2: without it `tauri::generate_context!()` has nothing to
//! read and the window crate fails before linking. One line, on purpose.

fn main() {
    tauri_build::build()
}

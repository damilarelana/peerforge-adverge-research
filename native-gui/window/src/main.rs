//! PeerForge Adverge — Tauri window binding (PART 319 §319.7).
//!
//! One window, one URL, no per-panel navigation in the shell: the web shell owns
//! routing and this process only hosts it. The five destinations are read from
//! the same contract the parity core validates, so the window cannot disagree
//! with `nav.js` about what the shell contains.
//!
//! Build requirements (Linux): `libwebkit2gtk-4.1-dev`, `libgtk-3-dev`, and the
//! Tauri crates from crates.io. `scripts/native_deps.sh` checks the first two and
//! prints the exact command; the crates are fetched by cargo on first build.
//!
//! This crate is intentionally separate from `../src-tauri` (the parity core),
//! which has no dependencies and builds offline. A window that needs WebKit and a
//! model that needs nothing should not share a build unit.

use std::fs;
use std::path::{Path, PathBuf};

#[cfg(target_os = "linux")]
use webkit2gtk::{LoadEvent, PrintOperation, PrintOperationExt, WebViewExt};

fn contract_path() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../nav_contract.tsv")
}

/// The five destination ids, read from the contract rather than hard-coded.
fn destinations() -> Vec<String> {
    let text = fs::read_to_string(contract_path()).unwrap_or_default();
    text.lines()
        .filter(|line| line.starts_with("dest\t"))
        .filter_map(|line| line.split('\t').nth(1).map(|id| id.to_string()))
        .collect()
}

/// The console this window hosts.
///
/// `tauri.conf.json` names the packaged default (port 8593). `PEERFORGE_URL`
/// overrides it, which is what lets the window host a checkout on another port
/// without editing the config — and `PF_EXPECT_COMMIT` makes the window *say*
/// which build it landed on, so a stale packaged service (measured: an installed
/// copy from the previous day, still listening while the tree moved on) is
/// visible instead of looking like a CSS regression.
fn console_url() -> String {
    std::env::var("PEERFORGE_URL")
        .ok()
        .filter(|value| value.starts_with("http://") || value.starts_with("https://"))
        .unwrap_or_else(|| "http://127.0.0.1:8593".to_string())
}

/// The page's Print / PDF button reaches this command through the Tauri IPC
/// object the window already exposes. The command runs the native
/// `WebKitPrintOperation` on the live page; the page itself is unchanged.
///
/// Tauri 2.12's `WebviewWindow::print()` is macOS-only, and on Linux
/// WebKitGTK the web `window.print()` opens no dialog. This command is the
/// missing embedder: it creates the print operation and shows its dialog.
#[tauri::command]
fn pf_print(window: tauri::WebviewWindow) -> Result<(), String> {
    #[cfg(target_os = "linux")]
    {
        window
            .with_webview(|webview| {
                let view = webview.inner();
                let operation = PrintOperation::new(&view);
                operation.run_dialog(None::<&gtk::Window>);
            })
            .map_err(|error| error.to_string())?;
    }
    Ok(())
}

/// Ask the operating system for a folder to save the final-output files into.
///
/// The console service runs as the `peerforge` account and cannot write into
/// the desktop user's directories, so the save location is chosen and written
/// by this window (running as the desktop user) instead. A cancelled dialog
/// returns `None`; the caller keeps its previous session choice.
#[tauri::command]
fn pf_choose_save_dir(
    window: tauri::WebviewWindow,
    start: Option<String>,
) -> Result<Option<String>, String> {
    #[cfg(target_os = "linux")]
    {
        use gtk::prelude::*;
        let parent = window.gtk_window().ok();
        let dialog = gtk::FileChooserNative::new(
            Some("Choose a folder to save files"),
            parent.as_ref(),
            gtk::FileChooserAction::SelectFolder,
            Some("Select folder"),
            Some("Cancel"),
        );
        dialog.set_modal(true);
        if let Some(folder) = start
            .as_deref()
            .filter(|value| !value.trim().is_empty())
            .map(PathBuf::from)
            .or_else(default_save_dir)
        {
            let _ = dialog.set_current_folder(folder);
        }
        let response = dialog.run();
        let chosen = if response == gtk::ResponseType::Accept {
            dialog
                .file()
                .and_then(|file| file.path())
                .or_else(|| dialog.current_folder())
                .map(|path| path.to_string_lossy().into_owned())
        } else {
            None
        };
        dialog.hide();
        Ok(chosen)
    }
    #[cfg(not(target_os = "linux"))]
    {
        let _ = (window, start);
        Err("the native folder chooser is available on Linux only".to_string())
    }
}

#[cfg(target_os = "linux")]
fn default_save_dir() -> Option<PathBuf> {
    let home = std::env::var_os("HOME").map(PathBuf::from)?;
    let downloads = home.join("Downloads");
    if downloads.is_dir() {
        Some(downloads)
    } else if home.is_dir() {
        Some(home)
    } else {
        None
    }
}

fn b64_value(byte: u8) -> Option<u8> {
    match byte {
        b'A'..=b'Z' => Some(byte - b'A'),
        b'a'..=b'z' => Some(byte - b'a' + 26),
        b'0'..=b'9' => Some(byte - b'0' + 52),
        b'+' => Some(62),
        b'/' => Some(63),
        _ => None,
    }
}

fn decode_base64(text: &str) -> Result<Vec<u8>, String> {
    let mut out = Vec::with_capacity(text.len() * 3 / 4);
    let mut buffer: u32 = 0;
    let mut bits: u32 = 0;
    for byte in text.bytes() {
        if byte == b'=' || byte.is_ascii_whitespace() {
            continue;
        }
        let value = b64_value(byte)
            .ok_or_else(|| "the file data is not valid base64".to_string())?;
        buffer = (buffer << 6) | value as u32;
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push(((buffer >> bits) & 0xff) as u8);
        }
    }
    Ok(out)
}

fn safe_file_name(name: &str) -> Result<String, String> {
    let trimmed = name.trim();
    if trimmed.is_empty() || trimmed.len() > 255 {
        return Err("the file name is empty or too long".to_string());
    }
    if trimmed == "." || trimmed == ".." || trimmed.starts_with('.') {
        return Err("the file name must be a visible file name".to_string());
    }
    if trimmed.contains('/')
        || trimmed.contains('\\')
        || trimmed.contains('\0')
        || trimmed.chars().any(|character| character.is_control())
    {
        return Err("the file name must not contain a path separator".to_string());
    }
    Ok(trimmed.to_string())
}

fn write_saved_file(directory: &Path, name: &str, bytes: &[u8]) -> Result<PathBuf, String> {
    if !directory.is_absolute() {
        return Err("the save folder must be an absolute path".to_string());
    }
    if !directory.is_dir() {
        return Err(format!(
            "the save folder is not available: {}",
            directory.display()
        ));
    }
    let filename = safe_file_name(name)?;
    let target = directory.join(&filename);
    let stamp = format!(
        "{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|value| value.as_nanos())
            .unwrap_or(0)
    );
    let temporary = directory.join(format!(".{}.pf-tmp-{}", filename, stamp));
    fs::write(&temporary, bytes)
        .map_err(|error| format!("could not write {}: {}", target.display(), error))?;
    if let Err(error) = fs::rename(&temporary, &target) {
        let _ = fs::remove_file(&temporary);
        return Err(format!("could not write {}: {}", target.display(), error));
    }
    Ok(target)
}

/// Write the exact bytes the page prepared into the folder the person chose.
///
/// The dialog session owns the folder; this command accepts only one plain
/// file name inside it, decodes the base64 payload and writes atomically so a
/// failed save never leaves a half-written file under the requested name.
#[tauri::command]
fn pf_save_file(dir: String, name: String, data_b64: String) -> Result<String, String> {
    let directory = PathBuf::from(dir.trim());
    let bytes = decode_base64(&data_b64)?;
    let target = write_saved_file(&directory, &name, &bytes)?;
    Ok(target.to_string_lossy().into_owned())
}

/// Give the page's existing `window.print()` the native command.
///
/// The console's Print / PDF button is unchanged: the host injects this shim
/// after the page loads, and `window.print()` calls the command above when the
/// Tauri IPC object is present. In a browser the shim is never injected, so the
/// native `window.print()` path is untouched. It does not read the page's DOM,
/// the reference modal, or any cross-repo surface.
#[cfg(target_os = "linux")]
fn install_print_bridge(window: &tauri::WebviewWindow) {
    let script = r#"(function () {
        if (window.__PF_PRINT_BRIDGE__) { return; }
        window.__PF_PRINT_BRIDGE__ = true;
        var nativePrint = window.print;
        window.print = function () {
            if (window.__TAURI_INTERNALS__ && window.__TAURI_INTERNALS__.invoke) {
                window.__TAURI_INTERNALS__.invoke("pf_print");
                return;
            }
            if (nativePrint) { nativePrint.apply(window, arguments); }
        };
    })();"#;
    let window_for_load = window.clone();
    let _ = window.with_webview(move |webview| {
        let view = webview.inner();
        view.connect_load_changed(move |_, event| {
            if event == LoadEvent::Finished {
                let _ = window_for_load.eval(script);
            }
        });
    });
    // The setup hook can run before the first navigation commits; applying it
    // once here covers a page that was already loaded when the handler attached.
    let _ = window.eval(script);
}

fn main() {
    let ids = destinations();
    assert_eq!(
        ids.len(),
        5,
        "nav_contract.tsv must name five destinations before the window can open"
    );
    let url = console_url();
    println!(
        "peerforge-window: {} destinations from the contract, hosting {}",
        ids.len(),
        url
    );

    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            pf_print,
            pf_choose_save_dir,
            pf_save_file
        ])
        .setup(move |app| {
            use tauri::Manager;
            // The window itself comes from `tauri.conf.json` — the packaging gate
            // pins that URL to the packaged console, so it is the default and not
            // a thing to rebuild here. A checkout on another port is reached by
            // navigating the existing window, which leaves the packaged config
            // (and its CHK-1117 assertion) untouched.
            if let Some(window) = app.get_webview_window("main") {
                #[cfg(target_os = "linux")]
                install_print_bridge(&window);
                if url != "http://127.0.0.1:8593" {
                    let parsed: tauri::Url = url.parse().expect("PEERFORGE_URL must be a URL");
                    window.navigate(parsed)?;
                    println!("peerforge-window: navigated to {}", url);
                }
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running the PeerForge window");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base64_round_trips_the_saved_payload() {
        let bytes = decode_base64("aGVsbG8gd29ybGQ=").expect("valid base64");
        assert_eq!(bytes, b"hello world");
        assert!(decode_base64("not base64!").is_err());
    }

    #[test]
    fn a_save_name_cannot_escape_the_chosen_folder() {
        assert!(safe_file_name("../escape.md").is_err());
        assert!(safe_file_name("nested/file.md").is_err());
        assert!(safe_file_name(".hidden").is_err());
        assert_eq!(safe_file_name("report.md").unwrap(), "report.md");
    }

    #[test]
    fn writing_replaces_the_target_and_leaves_no_temporary_file() {
        let directory = std::env::temp_dir().join(format!(
            "pf-save-test-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|value| value.as_nanos())
                .unwrap_or(0)
        ));
        fs::create_dir_all(&directory).unwrap();
        let target = write_saved_file(&directory, "peerforge-save-unit-test.txt", b"one")
            .expect("write");
        assert_eq!(fs::read(&target).unwrap(), b"one");
        let second = write_saved_file(&directory, "peerforge-save-unit-test.txt", b"two")
            .expect("overwrite");
        assert_eq!(fs::read(&second).unwrap(), b"two");
        let leftovers: Vec<_> = fs::read_dir(&directory)
            .unwrap()
            .filter_map(|entry| entry.ok())
            .filter(|entry| {
                entry
                    .file_name()
                    .to_string_lossy()
                    .starts_with(".peerforge-save-unit-test.txt.pf-tmp-")
            })
            .collect();
        assert!(leftovers.is_empty(), "temporary file left behind");
        fs::remove_dir_all(&directory).unwrap();
    }
}

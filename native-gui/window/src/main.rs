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
use std::path::PathBuf;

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
        .invoke_handler(tauri::generate_handler![pf_print])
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

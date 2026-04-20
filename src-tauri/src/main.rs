// Prevents additional console window on Windows in release, DO NOT REMOVE!!
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::OnceLock;
use std::thread;
use std::time::Duration;
use tauri::Emitter;
use tauri_plugin_dialog;
use url::Url;

/// 子进程 Python 服务实际监听的端口（启动时分配，避免固定 8000 被占用）
static PYTHON_SERVER_PORT: OnceLock<u16> = OnceLock::new();

/// 向操作系统申请一个当前可用的本地 TCP 端口，交给 uvicorn 使用。
/// 注意：释放 `TcpListener` 后到子进程完成 `bind` 之间仍存在极小的竞态窗口。
fn pick_free_port() -> u16 {
    let listener = TcpListener::bind("127.0.0.1:0").expect("无法绑定 127.0.0.1 以分配端口");
    listener
        .local_addr()
        .expect("local_addr")
        .port()
}

/// 等待子进程在 `port` 上开始监听（导入 torch 等可能很慢，否则首包 `reqwest` 会 connection refused）
fn wait_for_local_port(port: u16, attempts: u32) {
    for _ in 0..attempts {
        if TcpStream::connect(("127.0.0.1", port)).is_ok() {
            return;
        }
        thread::sleep(Duration::from_millis(100));
    }
    panic!(
        "在 {attempts} 次尝试内未连上 127.0.0.1:{port}，请确认 Python 子进程已启动且未在 import 阶段崩溃"
    );
}

/// 优先使用仓库根目录 `.venv\Scripts\python.exe`（相对 `src-tauri` 为 `..\.venv`），避免误用 `..\..\` 指到项目外。
fn resolve_python_exe() -> PathBuf {
    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let venv_python = manifest_dir.join("../.venv/Scripts/python.exe");
    if venv_python.exists() {
        venv_python
            .canonicalize()
            .expect(".venv\\Scripts\\python.exe 路径无效")
    } else {
        PathBuf::from("python")
    }
}

fn spawn_python_process(handle: tauri::AppHandle) {
    let port = pick_free_port();
    PYTHON_SERVER_PORT
        .set(port)
        .expect("Python 服务端口应只初始化一次");

    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let server_py = manifest_dir
        .join("python/server.py")
        .canonicalize()
        .expect("找不到 src-tauri/python/server.py");

    let python_exe = resolve_python_exe();

    let mut child = Command::new(&python_exe)
        .arg(&server_py)
        .arg(port.to_string())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .spawn()
        .unwrap_or_else(|e| {
            panic!(
                "启动 Python 失败: {e}。请确认已创建仓库根目录 .venv 并已安装依赖，或系统 PATH 中有 python。当前解释器: {}",
                python_exe.display()
            );
        });
    let stdout = child.stdout.take().expect("已设置 stdout 为 piped");
    thread::spawn(move || {
        let reader = BufReader::new(stdout);
        for line in reader.lines().map_while(Result::ok) {
            if line.starts_with("DOWNLOAD::") {
                let parts: Vec<&str> = line.split("::").collect();
                if parts.len() == 3 {
                    let func = parts[1];
                    let progress: f64 = parts[2].parse().unwrap_or(0.0);
                    let _ = handle.emit(
                        "progress",
                        serde_json::json!({ "func": func, "progress": progress }),
                    );
                }
            } else {
                // stdout 被 pipe 后不会出现在系统终端，转发便于调试
                eprintln!("[python] {line}");
            }
        }
        let _ = child.wait();
    });

    wait_for_local_port(port, 300);
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            spawn_python_process(app.handle().clone());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![image_process])
        .run(tauri::generate_context!())
        .expect("error");
}

#[tauri::command] // 将函数注册为前端可调用的 Tauri 命令
async fn image_process(path: String, feature: String) -> String { // 异步命令：接收路径字符串，返回响应文本
    println!("process: {}, feature: {}", path, feature);
    let port = *PYTHON_SERVER_PORT
        .get()
        .expect("Python 服务端口未初始化（start_python 是否已调用？）");
    // 必须用 query 编码：path 含中文、反斜杠、空格时，拼进字符串再 parse 会失败或截断
    let mut url = Url::parse(&format!("http://127.0.0.1:{port}/image_process"))
        .expect("image_process URL");
    url.query_pairs_mut()
        .append_pair("path", &path)
        .append_pair("feature", &feature);
    let res = reqwest::get(url) // 使用 reqwest 对 URL 发起 HTTP GET 请求
        .await // 挂起直到收到 HTTP 响应（异步等待）
        .unwrap() // 请求失败时 panic（生产环境宜改为错误处理）
        .text() // 将响应体解析为 UTF-8 字符串（异步读取 body）
        .await // 挂起直到 body 读取完成
        .unwrap(); // 读取 body 失败时 panic
    res // 将后端返回的字符串作为命令结果交给调用方
}

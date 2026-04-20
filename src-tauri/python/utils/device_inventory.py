import os
import torch
import platform
import psutil
import json
from utils.model_registry import MODEL_REGISTRY
from utils.model_downloader import ModelDownloader
from utils.progress_callback import progress_callback
from utils.model_registry import STRATEGY_CONFIG

def detect_gpu_detail():
    """检测GPU详细信息"""
    result = {
        "has_gpu": False,
        "is_nvidia": False,
        "cuda_available": False,
        "gpu_name": None,
        "vram": 0
    }
    # === 1、检查是否有GPU ===
    if torch.cuda.is_available():
        result["has_gpu"] = True
        result["cuda_available"] = True
        # 获取GPU信息
        gpu_name = torch.cuda.get_device_name(0)
        vram = torch.cuda.get_device_properties(0).total_memory / (1024 * 1024 * 1024)
        result["gpu_name"] = gpu_name
        result["vram"] = round(vram, 2)
        # 检查是否为NVIDIA GPU
        if "NVIDIA" in gpu_name.upper():
            result["is_nvidia"] = True
    else:
        # 兜底检查
        # windows 可用 vmic 
        try:
            import subprocess
            if platform.system() == "Windows":
                output = subprocess.check_output(
                    "vmic path win32_VideoController get name",
                    shell=True,
                ).decode("utf-8")
                if "NVIDIA" in output.upper():
                    result["has_gpu"] = True
                    result["is_nvidia"] = True
                    result["gpu_name"] = output.strip()
                elif "AMD" in output.upper() or "RADEON" in output.upper():
                    result["has_gpu"] = True
                    result["is_nvidia"] = False
                    result["gpu_name"] = output.strip()
                else:
                    result["has_gpu"] = False
        except:
            pass
    return result

def detect_system():
    """检测系统详细信息"""
    cpu_count = psutil.cpu_count(logical=True)
    memory = psutil.virtual_memory().total / (1024 * 1024 * 1024)
    return {
        "cpu_threads": cpu_count,
        "memory": round(memory, 2)
    }

def get_env_info():
    """获取环境信息"""
    gpu = detect_gpu_detail()
    system = detect_system()
    return {
        **gpu,
        **system
    }

def get_env():
    """缓存环境信息"""
    env = load_env()
    current_gpu = get_current_gpu()
    if env and env["gpu_name"] == current_gpu:
        return env
    else:
        env = get_env_info()
        with open("env_info.json", "w") as f:
            json.dump(env, f)
        return env

def load_env():
    try:
        with open("env_info.json", "r") as f:
            return json.load(f)
    except:
        return None
def get_current_gpu():
    if torch.cuda.is_available():
        return torch.cuda.get_device_name(0)
    else:
        return None
def select_strategy():
    env = get_env()
    if env["cuda_available"] and env["is_nvidia"]:
        if env["vram"] >= 8:
            return "high"
        else:
            return "mid"
    elif env["has_gpu"]:
        return "low_gpu"
    else:
        return "cpu"

def _model_files_ready(path: str) -> bool:
    if not path or not os.path.exists(path):
        return False
    if os.path.isdir(path):
        return bool(os.listdir(path))
    return os.path.getsize(path) > 0


def get_model(name: str, progress_callback=None):
    """获取模型"""
    config = MODEL_REGISTRY[name]
    if config.get("type") == "hf":
        path = config.get("path")
        if path and _model_files_ready(path):
            print(f"模型 {name} 已存在，跳过下载")
            return path
        print(f"模型 {name} 不存在，开始下载")
        download_from_hf(config.get("repo_id"), config.get("path"), progress_callback)
        return path
    path = config.get("path")
    if path and _model_files_ready(path):
        print(f"模型 {name} 已存在，跳过下载")
        return path
    print(f"模型 {name} 不存在，开始下载")
    download_model_files(name, progress_callback)
    return path


def download_model_files(name: str, progress_callback=None):
    """按注册表中的 url/path 下载单文件模型（目录类模型需另行扩展）。"""
    config = MODEL_REGISTRY[name]
    url = config.get("url")
    save_path = config.get("path")
    if not url or not save_path:
        raise ValueError(f"模型 {name} 缺少 url 或 path")
    downloader = ModelDownloader(progress_callback)
    parent = os.path.dirname(save_path.rstrip("/\\"))
    if parent:
        os.makedirs(parent, exist_ok=True)
    return downloader.download_model(name, url, save_path)

def download_from_hf(repo_id: str, local_dir: str, progress_callback=None):
    from huggingface_hub import snapshot_download
    snapshot_download(
        repo_id=repo_id,
        local_dir=local_dir,
        local_dir_use_symlinks=False,
        progress_callback=progress_callback,
    )

def prepare_models():
    strategy = select_strategy()
    model_ids = STRATEGY_CONFIG[strategy]
    if isinstance(model_ids, str):
        model_ids = [model_ids]
    paths = {}
    for model_id in model_ids:
        paths[model_id] = get_model(model_id, progress_callback)
    return paths
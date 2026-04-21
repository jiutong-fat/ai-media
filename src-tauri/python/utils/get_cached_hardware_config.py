import psutil
import onnxruntime as ort
from utils.enum import ModeLevel

# 使用一个全局变量缓存结果，避免重复检测
_HARDWARE_CACHE = None

def get_cached_hardware_config():
    global _HARDWARE_CACHE
    if _HARDWARE_CACHE is not None:
        return _HARDWARE_CACHE
    
    # 仅在首次调用时检测
    provider = ort.get_available_providers()
    ram_gb = psutil.virtual_memory().total // (1024 ** 3)

    has_gpu = "DmlExecutionProvider" in provider or "CUDAExecutionProvider" in provider
    if has_gpu and ram_gb >= 16:
        _HARDWARE_CACHE = ModeLevel.HIGH
    elif has_gpu and ram_gb >= 8:
        _HARDWARE_CACHE = ModeLevel.MEDIUM
    else:
        _HARDWARE_CACHE = ModeLevel.LOW
    return _HARDWARE_CACHE

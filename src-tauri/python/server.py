import sys

from fastapi import FastAPI
import uvicorn
from image.watermark import watermark

app = FastAPI()
@app.get("/image_process")
def image_process(path: str, feature: str):
    print("--------------------------------image_process--------------------------------", file=sys.stderr, flush=True)
    """与 Tauri image_process 命令对应的接口"""
    if feature == "watermark":
        print("--------------------------------watermark (route)--------------------------------", file=sys.stderr, flush=True)
        return watermark(path)
    else:
        return {"message": "Feature not supported", "feature": feature}

def _port_from_argv() -> int:
    if len(sys.argv) > 1:
        return int(sys.argv[1])
    return 8000


if __name__ == "__main__":
    port = _port_from_argv()
    print(f"Server is running on port {port}", file=sys.stderr, flush=True)
    # 由 Tauri 拉起时 stderr 继承控制台，uvicorn access_log 在 flush 时于 Windows 上可能 OSError 22
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port,
        access_log=False,
        log_level="warning",
    )

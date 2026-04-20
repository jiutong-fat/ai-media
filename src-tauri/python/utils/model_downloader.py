import os
import requests

class ModelDownloader:
    def __init__(self, progress_callback=None):
        """
        progress_callback: 进度回调函数
        """
        self.progress_callback = progress_callback
    def download_model(self, name: str, url: str, save_path: str):
        """
        下载模型
        支持断点续传、进度回调
        """
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

        temp_path = save_path + ".tmp"
        download_size = 0
        if os.path.exists(temp_path):
            download_size = os.path.getsize(temp_path)
        headers = {
            "Range": f"bytes={download_size}-"
        }
        response = requests.get(url, headers=headers, stream=True)
        total = int(response.headers.get("Content-Length", 0)) + download_size
        # 如果是断点续传，则使用追加模式
        mode = "ab" if download_size > 0 else "wb"
        with open(temp_path, mode) as f:
            for chunk in response.iter_content(chunk_size=1024*1024):
                if not chunk:
                    continue
                f.write(chunk)
                download_size += len(chunk)
                progress = download_size / total
                # === 回调进度 ===
                if self.progress_callback:
                    self.progress_callback(name, progress)
                else:
                    print(f"[{name}] progress: {progress*100:.2f}%")
        # 下载完成后，重命名临时文件为正式文件
        os.rename(temp_path, save_path)
        return save_path 
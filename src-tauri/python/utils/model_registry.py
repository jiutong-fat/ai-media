# type 取值说明：file 单文件 | hf HuggingFace | local 本地 | api 远程 | onnx
MODEL_REGISTRY = {
    "sam_vit_b": {
        "type": "file",
        "url": "https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth",
        "path": "models/sam/sam_vit_b.pth",
        "size": 375 * 1024 * 1024
    },
    "sd_inpaint": {
        "type": "hf",
        "url": "https://huggingface.co/runwayml/stable-diffusion-inpainting",
        "path": "models/sd/",
        "size": 4 * 1024 * 1024 * 1024
    }
}

# 值为「模型在 MODEL_REGISTRY 中的键」列表；勿存放整段 config dict（对 dict 迭代会得到 "url" 等键名）
STRATEGY_CONFIG = {
    "high": ["sam_vit_b", "sd_inpaint"],
    "mid": ["sam_vit_b"],
    "low_gpu": ["sd_inpaint"],
    "cpu": ["sam_vit_b"],
}
"""
PP-OCRv5 检测 + 识别 + 文本行方向分类（0°/180°）流水线。

从图像路径读取 BGR 图，经 det 得四边形框，透视裁剪后 rec 得文字；可选 cls 纠正倒置条带。
供 Tauri `image_process` 等接口调用，结果通过返回值与 stderr 结构化日志输出。
"""

import json  # 结构化日志序列化
import math  # 识别前 resize 时向上取整
import os  # 路径、环境变量、换行风格
import sys  # stderr 输出
import tempfile  # OCR_SAVE_REC 时保存裁剪图目录

from utils.get_cached_hardware_config import get_cached_hardware_config  # 高/中/低硬件档位
import onnxruntime as ort  # ONNX 推理
from utils.model_registry import MODEL_REGISTRY  # det/rec/cls/字典文件名
import cv2  # 图像与几何变换
import numpy as np  # 数组运算
from utils.load_dict import load_dict  # 字表（含 blank、空格）
from utils.enum import ModeLevel  # HIGH / MEDIUM / LOW

# det 可用 GPU(DML)；rec 与 cls 固定 CPU，避免同图 DML/CPU 数值不一致
PROVIDERS = ["DmlExecutionProvider", "CPUExecutionProvider"]
# 识别与方向分类会话统一走 CPU
REC_CLS_PROVIDERS = ["CPUExecutionProvider"]

# 相对本文件解析 onnx 与字典目录：python/image -> ../../onnx/orc
_ONNX_ORC_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "onnx", "orc"))

# 方向分类模型输入高×宽（OpenCV 为 width×height，此处 H=80,W=160 对应 NCHW 3×80×160）
CLS_INPUT_H, CLS_INPUT_W = 80, 160
# 判为 180° 所需最小 softmax 概率；过低易把正字旋转颠倒（可用环境变量 OCR_CLS_THRESH）
CLS_SCORE_THRESH = float(os.environ.get("OCR_CLS_THRESH", "0.9"))
# 识别画布基准宽度，与 Paddle Eval RecResizeImg [3,48,320] 一致（长句会加宽画布，见 rec_preprocess）
REC_BASE_IMAGE_W = int(os.environ.get("OCR_REC_IMAGE_W", "320"))
# DB 概率图二值化阈值；降低可增多检测框（环境变量 OCR_DET_THRESH）
DET_BITMAP_THRESH = float(os.environ.get("OCR_DET_THRESH", "0.3"))


def _stderr_line(obj: dict) -> None:
    """
    将调试信息打成一行 JSON 写到 stderr。

    使用 UTF-8 字节写入 buffer，Windows 下换行使用 CRLF，减少多行日志粘连。
    字段统一带 "_ocr": 1 便于从其它 stderr 中过滤。

    Args:
        obj: 要合并进日志条目的键值对（会与 _ocr 合并）。

    Returns:
        None
    """
    payload = {"_ocr": 1, **obj}  # 固定标记 + 业务字段
    sep = "\r\n" if os.name == "nt" else "\n"  # Windows 控制台习惯 CRLF
    # 中文直接输出（ensure_ascii=False）；separators 压缩为紧凑 JSON
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str) + sep
    try:
        sys.stderr.buffer.write(line.encode("utf-8"))  # 避免 TextIO 编码层二次转义
        sys.stderr.buffer.flush()  # 尽快落盘便于实时看日志
    except (AttributeError, OSError):
        sys.stderr.write(line)  # 无 buffer 时退回文本流
        sys.stderr.flush()


def _onnx_orc_path(name: str) -> str:
    """
    拼接 onnx/orc 目录下的单个模型或字典文件的绝对路径。

    Args:
        name: 文件名，如 ch_PP-OCRv5_det_server.onnx

    Returns:
        完整路径字符串。
    """
    return os.path.join(_ONNX_ORC_DIR, name)  # 与 _ONNX_ORC_DIR 拼接


def order_box_corners_clockwise(box: np.ndarray) -> np.ndarray:
    """
    将检测得到的四个角点排序为 [左上, 右上, 右下, 左下]，与 getPerspectiveTransform 目标顺序一致。

    Args:
        box: shape (4, 2) 的浮点或整数角点数组。

    Returns:
        shape (4, 2) 的 float32 角点，顺序已规范化。
    """
    pts = box.astype(np.float32)  # 透视变换需要 float32
    rect = np.zeros((4, 2), dtype=np.float32)  # 输出四角容器
    s = pts.sum(axis=1)  # 每个点 x+y；左上和右下在极值处
    rect[0] = pts[np.argmin(s)]  # 左上：和最小
    rect[2] = pts[np.argmax(s)]  # 右下：和最大
    diff = np.diff(pts, axis=1).flatten()  # y-x；右上与左下在极值处
    rect[1] = pts[np.argmin(diff)]  # 右上
    rect[3] = pts[np.argmax(diff)]  # 左下
    return rect  # 已排序四角


def rec_logits_to_time_major(preds: np.ndarray) -> np.ndarray:
    """
    将识别网络输出整理为 (batch, 时间步 T, 类别数 C)，保证最后一维为字表长度。

    部分 ONNX 导出为 (N, C, T)，若 C > T 则转置为 (N, T, C)。

    Args:
        preds: 三维 logits 数组。

    Returns:
        形状 (N, T, C) 的数组；非三维则原样返回。
    """
    if preds.ndim != 3:  # 非预期维数则不改动
        return preds
    _, a, b = preds.shape  # 后两维判断是 T,C 还是 C,T
    if a > b:  # 类别数通常远大于时间步
        return np.transpose(preds, (0, 2, 1))  # 交换为时间维在中间
    return preds  # 已是 (N, T, C)


def det_output_to_heatmap(det_out0: np.ndarray) -> np.ndarray:
    """
    从检测模型「第一个输出」中取出二维文本概率热力图 (H, W)。

    Args:
        det_out0: session.run 返回列表中的第 0 项，可能是 (N,C,H,W) 或 (N,H,W) 等。

    Returns:
        float32 的 (H, W) 概率图。

    Raises:
        ValueError: 维数无法解析时。
    """
    pred = np.asarray(det_out0, dtype=np.float32)  # 统一为 float32 便于阈值比较
    if pred.ndim == 4:  # NCHW：取 batch0、通道 0（DB 概率图）
        return pred[0, 0, :, :]
    if pred.ndim == 3:  # NHW 或 CHW 视作单通道图组
        return pred[0, :, :]  # 取第一层得到 HW
    if pred.ndim == 2:  # 已是 HW
        return pred
    raise ValueError(f"det output unexpected shape {pred.shape}")  # 不支持的布局


def select_rec_ctc_logits(raw_outputs: list, charset_len: int) -> np.ndarray | None:
    """
    在 onnxruntime 多个输出中选取 CTC 分支的 logits（最后一维等于字表类别数）。

    PP-OCRv5 rec 含 MultiHead，错误选用 NRTR 等输出会导致解码失败或乱码。
    可通过环境变量 OCR_REC_OUT_INDEX 指定使用第几个输出（0 起始）。

    Args:
        raw_outputs: `session.run` 返回的列表。
        charset_len: 字表长度（含 blank 与空格等），与模型 C 维一致。

    Returns:
        形状 (N, T, C) 且 C==charset_len 的数组；找不到则返回第一个三维张量或 None。
    """
    idx_env = os.environ.get("OCR_REC_OUT_INDEX", "").strip()  # 可选强制输出下标
    if idx_env.isdigit():  # 用户指定了数字下标
        i = int(idx_env)  # 解析为整数
        if 0 <= i < len(raw_outputs):  # 下标合法
            x = np.asarray(raw_outputs[i])  # 取出该输出
            if x.ndim == 2:  # 缺 batch 维则补上
                x = x[np.newaxis, ...]
            if x.ndim == 3:  # 仅处理三维 logits
                return rec_logits_to_time_major(x)  # 统一为 N,T,C
        return None  # 下标非法或形状不对
    fallback: np.ndarray | None = None  # 若没有完美匹配，保留第一个三维张量备用
    for out in raw_outputs:  # 遍历所有输出
        if not isinstance(out, np.ndarray):  # 跳过非数组
            continue
        x = out  # 当前候选
        if x.ndim == 2:  # 补 batch 维
            x = x[np.newaxis, ...]
        if x.ndim != 3:  # 只认三维
            continue
        tm = rec_logits_to_time_major(x)  # 整理时间维
        if fallback is None:  # 记录第一个三维结果
            fallback = tm
        if tm.shape[-1] == charset_len:  # 类别维与字表一致 → 认定为 CTC
            return tm
    return fallback  # 无精确匹配则退回首个三维（可能仍不匹配，上层会打 warn）


def decode_ctc(indices: np.ndarray, charset: list) -> str:
    """
    CTC 贪心解码：索引 0 为 blank；重复非 blank 合并；遇 blank 重置重复状态。

    Args:
        indices: 每个时间步的 argmax 类别索引，一维或可从 batch 中取出的序列。
        charset: load_dict 返回的列表，下标与模型类别对齐。

    Returns:
        解码后的字符串。
    """
    parts: list[str] = []  # 字符片段累积
    prev: int | None = None  # 上一非 blank 类别，用于去重
    for c in indices:  # 按时间步遍历
        c = int(c)  # 标量化
        if c == 0:  # blank：断开重复链
            prev = None
            continue
        if prev is not None and c == prev:  # CTC 重复折叠
            continue
        if 0 <= c < len(charset):  # 索引在字表范围内
            ch = charset[c]  # 取字符
            if ch == "blank":  # 字表中占位符，跳过
                continue
            parts.append(ch)  # 追加有效字符
        prev = c  # 更新上一字符
    return "".join(parts)  # 拼成字符串


def cls_preprocess_for_orient(crop_bgr: np.ndarray) -> np.ndarray:
    """
    将条带裁剪图 BGR 转为方向分类模型输入：NCHW float32，归一化到约 [-1,1]。

    Args:
        crop_bgr: OpenCV BGR  uint8 图像。

    Returns:
        shape (1, 3, 80, 160) 的数组。
    """
    img = cv2.resize(crop_bgr, (CLS_INPUT_W, CLS_INPUT_H), interpolation=cv2.INTER_LINEAR)  # 固定输入尺寸
    img = img.astype(np.float32)  # 浮点归一化
    img = (img / 255.0 - 0.5) / 0.5  # 与 Paddle 常见 cls 预处理一致
    return img.transpose((2, 0, 1))[np.newaxis, :]  # HWC→CHW，加 N 维


def apply_textline_orientation(crop_bgr: np.ndarray, cls_session: ort.InferenceSession) -> np.ndarray:
    """
    用 textline_ori_cls 判断条带是否倒置（180°）；仅在置信度足够时旋转纠正。

    环境变量 OCR_SKIP_CLS=1/true/yes 时跳过分类，直接返回原图。

    Args:
        crop_bgr: 透视校正后的 BGR 条带。
        cls_session: 方向分类 ONNX 会话。

    Returns:
        可能需要旋转 180° 后的 BGR 图像。
    """
    if os.environ.get("OCR_SKIP_CLS", "").strip() in ("1", "true", "yes"):  # 显式关闭 cls
        return crop_bgr  # 原样返回
    inp_name = cls_session.get_inputs()[0].name  # 动态读取输入名（多为 x）
    blob = cls_preprocess_for_orient(crop_bgr)  # 构造张量
    logits = cls_session.run(None, {inp_name: blob})[0]  # 取第一个输出
    vec = logits[0].astype(np.float64)  # 单条样本的 logits，双精度 softmax 更稳
    e = np.exp(vec - np.max(vec))  # 数值稳定的 exp
    prob = (e / e.sum()).astype(np.float32)  # 两类概率
    label = int(np.argmax(prob))  # 0 正 / 1 倒
    if label == 1 and prob[label] >= CLS_SCORE_THRESH:  # 判定为倒置且够自信
        return cv2.rotate(crop_bgr, cv2.ROTATE_180)  # 旋转纠正
    return crop_bgr  # 保持方向


def watermark(path: str):
    """
    对给定路径图像跑完整 OCR：检测 → 排序 → 裁剪 →（可选）方向分类 → 识别。

    Args:
        path: 图像文件路径（支持中文路径，内部用 np.fromfile + imdecode）。

    Returns:
        {"success": True, "texts": [...]} 或 invalid_image 时 success False。
    """
    hardware_config = get_cached_hardware_config()  # HIGH/MEDIUM/LOW
    ocrOptions = MODEL_REGISTRY["ORC"][hardware_config]  # 当前档位对应的四个文件名
    ocr_det_path = _onnx_orc_path(ocrOptions["det"])  # 检测模型路径
    ocr_rec_path = _onnx_orc_path(ocrOptions["rec"])  # 识别模型路径
    ocr_text = load_dict(_onnx_orc_path(ocrOptions["text"]))  # 字表列表
    ocr_cls_path = _onnx_orc_path(ocrOptions["cls"])  # 方向分类模型路径
    session = ort.InferenceSession(ocr_det_path, providers=PROVIDERS)  # 加载 det
    data = np.fromfile(path, dtype=np.uint8)  # 二进制读文件，避免中文路径 imread 失败
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)  # 解码为 BGR
    if image is None:  # 非图像或损坏
        return {"success": False, "error": "invalid_image", "texts": []}  # 提前返回
    img_det_result = det_preprocess(image)  # 缩放与归一化到 det 输入
    img_det = img_det_result["image"]  # NCHW 张量
    new_w = img_det_result["new_w"]  # 送入网络的宽（用于框映射）
    new_h = img_det_result["new_h"]  # 送入网络的高
    outputs = session.run(None, {session.get_inputs()[0].name: img_det})  # det 推理
    # write_det_result(outputs, image, new_w, new_h)  # 可选：调试可视化热力图与框
    boxes = post_process_det(outputs, image, new_w, new_h)  # 热力图→轮廓→四边形
    if not boxes:  # 无任何文本区域
        _stderr_line({"warn": "det_zero_boxes", "thresh": DET_BITMAP_THRESH})  # 提示可调低阈值
    boxes = sort_boxes_reading_order(boxes)  # 阅读顺序排序
    rec_session = ort.InferenceSession(ocr_rec_path, providers=REC_CLS_PROVIDERS)  # 识别会话
    cls_session = ort.InferenceSession(ocr_cls_path, providers=REC_CLS_PROVIDERS)  # cls 会话
    textList: list[str] = []  # 每框一行识别结果
    for idx, box in enumerate(boxes):  # 逐框识别
        rec_image = get_rotate_crop_image(image, box, cls_session)  # 透视拉直 + 方向
        if os.environ.get("OCR_SAVE_REC", "").strip() in ("1", "true", "yes"):  # 调试保存裁剪
            cv2.imwrite(
                os.path.join(tempfile.gettempdir(), f"ai_media_rec_{idx}.png"),  # 系统临时目录
                rec_image,  # 送入 rec 前的条带
            )
        ch, cw = rec_image.shape[:2]  # 裁剪高宽
        if min(ch, cw) < 4:  # 过小不送识别
            _stderr_line({"box": idx, "text": "", "skip": "crop_too_small", "h": ch, "w": cw})  # 记录原因
            textList.append("")  # 占位空串
            continue  # 下一框
        rec_image = rec_preprocess(rec_image)  # 缩放到 [3,48,W] 与归一化
        raw_rec = rec_session.run(None, {rec_session.get_inputs()[0].name: np.asarray(rec_image)})  # rec 推理
        preds = select_rec_ctc_logits(raw_rec, len(ocr_text))  # 选对 CTC 输出
        if preds is None:  # 没有可用三维输出
            _stderr_line({"box": idx, "error": "rec_no_3d_output", "n_out": len(raw_rec)})  # 调试
            textList.append("")
            continue
        nc = preds.shape[-1]  # 类别数
        if nc != len(ocr_text):  # 与字表不一致仍尝试解码，但打警告
            _stderr_line(
                {
                    "box": idx,
                    "warn": "charset_len_mismatch",
                    "pred_classes": int(nc),
                    "charset_len": len(ocr_text),
                    "out_shapes": [list(o.shape) for o in raw_rec if isinstance(o, np.ndarray)],
                }
            )
        index = preds.argmax(axis=-1)  # 每步最大类
        seq = index[0] if index.ndim > 1 else index  # 去掉 batch 维得到一维序列
        res_text = decode_ctc(seq, ocr_text)  # CTC 转字符串
        log_payload: dict = {"box": idx, "text": res_text, "chars": len(res_text)}  # 常规日志字段
        if os.environ.get("OCR_DEBUG"):  # 更详细的 argmax 统计
            log_payload["idx_unique"] = [int(x) for x in np.unique(seq)]  # 出现过的类别
            log_payload["idx_max"] = int(seq.max())  # 最大类别 id
            log_payload["rec_in_shape"] = list(rec_image.shape)  # 送入网络的形状
        _stderr_line(log_payload)  # 单行 JSON
        textList.append(res_text)  # 收集结果
    _stderr_line({"textList": textList})  # 整图所有文本列表

    return {
        "success": True,  # 图像可读且流程跑完
        "texts": textList,  # 与 boxes 顺序一致
    }


def rec_preprocess(image: np.ndarray):
    """
    识别分支图像预处理，对齐 PaddleOCR `resize_norm_img_chinese`。

    高度固定 48，宽度按宽高比放大，再 pad 到画布宽；像素先 /255 再映射到约 [-1,1]。

    Args:
        image: BGR uint8，一般为条带裁剪图。

    Returns:
        float32，shape (1, 3, 48, canvas_w)，NCHW。
    """
    imgC, imgH = 3, 48  # 通道数与固定高度
    imgW = REC_BASE_IMAGE_W  # 基准宽度（如 320），用于最小宽高比
    h, w = image.shape[:2]  # 原裁剪尺寸
    max_wh_ratio = imgW * 1.0 / imgH  # 配置里的最大宽/高比
    ratio = w * 1.0 / h  # 当前条带宽高比
    max_wh_ratio = max(max_wh_ratio, ratio)  # 画布至少能容纳整条带
    canvas_w = int(imgH * max_wh_ratio)  # 实际画布宽度（可能大于 320）
    if math.ceil(imgH * ratio) > canvas_w:  # 极宽时裁到画布宽
        resized_w = canvas_w
    else:
        resized_w = int(math.ceil(imgH * ratio))  # 按比例计算的像素宽
    resized_w = max(1, resized_w)  # 至少 1 像素
    resized_image = cv2.resize(image, (resized_w, imgH), interpolation=cv2.INTER_LINEAR)  # 双线性缩放
    resized_image = resized_image.astype(np.float32)  # 浮点
    resized_image = resized_image.transpose((2, 0, 1)) / 255.0  # HWC→CHW 并缩放到 [0,1]
    resized_image -= 0.5  # Paddle 归一化第二步
    resized_image /= 0.5  # 映射到约 [-1, 1]
    padding_im = np.zeros((imgC, imgH, canvas_w), dtype=np.float32)  # 右侧填零
    padding_im[:, :, 0:resized_w] = resized_image  # 左对齐放置内容
    return padding_im[np.newaxis, :]  # 加 batch 维


def sort_boxes_reading_order(boxes: list) -> list:
    """
    将检测框按人类阅读顺序排序：先按行（中心 y 分桶），再按列（中心 x）。

    Args:
        boxes: 四边形列表，每项为 (4,2) 的角点数组。

    Returns:
        排序后的 boxes 新列表。
    """

    def sort_key(b: np.ndarray) -> tuple:
        c = np.mean(b.reshape(4, 2), axis=0)  # 框中心点
        return (round(float(c[1]) / 16.0), float(c[0]))  # 行桶 + 列坐标

    return sorted(boxes, key=sort_key)  # Python 稳定排序


def det_preprocess(image: np.ndarray):
    """
    检测分支：按硬件档位限制长边，缩放到 32 的倍数，RGB + ImageNet 均值方差，转 NCHW。

    Args:
        image: 原始 BGR uint8 全图。

    Returns:
        dict: image (NCHW float32), new_w, new_h（网络输入宽高，用于后处理映射）。
    """
    ori_h, ori_w = image.shape[:2]  # 原图尺寸
    hardware_config = get_cached_hardware_config()  # 决定长边上限
    limit_side_len = 32 * 30  # 默认长边上限
    if hardware_config == ModeLevel.HIGH:  # 高配置：更大输入
        limit_side_len = 32 * 40
    elif hardware_config == ModeLevel.MEDIUM:  # 中档
        limit_side_len = 32 * 30
    elif hardware_config == ModeLevel.LOW:  # 低配置：更快
        limit_side_len = 32 * 15
    h, w = ori_h, ori_w  # 当前计算用尺寸
    ratio = 1.0  # 相对原图缩放系数
    if max(h, w) > limit_side_len:  # 需要缩小
        if h > w:  # 竖图
            ratio = float(limit_side_len) / h
        else:  # 横图
            ratio = float(limit_side_len) / w
    new_w = int(w * ratio)  # 缩放后宽
    new_h = int(h * ratio)  # 缩放后高

    new_w = int(round(new_w / 32.0) * 32.0)  # 对齐 32
    new_h = int(round(new_h / 32.0) * 32.0)
    if new_w <= 0:
        new_w = 32  # 防止为 0
    if new_h <= 0:
        new_h = 32
    image = cv2.resize(image, (new_w, new_h))  # 缩放原图副本（覆盖局部变量 image）
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)  # det 用 RGB
    image = image.astype("float32")  # 浮点图
    mean = np.array([0.485, 0.456, 0.406]).reshape((1, 1, 3)).astype("float32")  # ImageNet mean
    std = np.array([0.229, 0.224, 0.225]).reshape((1, 1, 3)).astype("float32")  # ImageNet std
    image = (image / 255.0 - mean) / std  # 标准化
    image = image.transpose((2, 0, 1))  # HWC→CHW
    image = image[np.newaxis, :]  # NCHW
    return {
        "image": image,  # 网络输入
        "new_w": new_w,  # 宽（用于框从特征图映射回原图）
        "new_h": new_h,  # 高
    }


def write_det_result(outputs, image: np.ndarray, new_w: int, new_h: int):
    """
    调试：将检测热力图、叠加图、轮廓框可视化写入当前工作目录下的 png。

    Args:
        outputs: det session.run 的完整输出列表或元组（此处取第 0 项）。
        image: 原始 BGR 图（用于叠加上色与画框）。
        new_w: 网络输入宽。
        new_h: 网络输入高。

    Returns:
        None
    """
    heatmap = det_output_to_heatmap(outputs[0])  # 单通道概率
    ori_h, ori_w = image.shape[:2]  # 原图大小

    heatmap_uint8 = (heatmap * 255.0).astype("uint8")  # 可视化用 8 位灰度
    cv2.imwrite("1_heatmap.png", heatmap_uint8)  # 保存热力图

    heatmap_color = cv2.applyColorMap(cv2.resize(heatmap_uint8, (ori_w, ori_h)), cv2.COLORMAP_JET)  # 伪彩到原图大小
    overlay = cv2.addWeighted(image, 0.5, heatmap_color, 0.5, 0)  # 与原图混合
    cv2.imwrite("2_overlay.png", overlay)  # 保存叠加图

    thresh = DET_BITMAP_THRESH  # 与 post_process 一致
    bitmap = (heatmap > thresh).astype("uint8") * 255  # 二值 mask
    contours, _ = cv2.findContours(bitmap, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)  # 外轮廓
    box_image = image.copy()  # 画布
    scale_h, scale_w = ori_h / new_h, ori_w / new_w  # 坐标放大到原图
    for cnt in contours:  # 每个连通域
        if cv2.contourArea(cnt) < 10:
            continue  # 太小忽略
        rect = cv2.minAreaRect(cnt)  # 最小外接旋转矩形
        w2 = rect[1][0] * 1.5  # 放宽宽
        h2 = rect[1][1] * 1.5  # 放宽高
        box = cv2.boxPoints((rect[0], (w2, h2), rect[2]))  # 四角

        box[:, 0] *= scale_w  # x 映射
        box[:, 1] *= scale_h  # y 映射
        box = box.astype(np.int32)  # 绘制用整型
        cv2.polylines(box_image, [box], True, (0, 255, 0), 2)  # 绿色框
    cv2.imwrite("3_box_image.png", box_image)  # 保存带框图


def post_process_det(outputs, image, new_w, new_h):
    """
    从检测输出得到原图坐标系下的四边形框列表（含适度 expand）。

    Args:
        outputs: det 推理原始输出。
        image: 原图 BGR（取尺寸用于缩放比）。
        new_w: det 输入宽。
        new_h: det 输入高。

    Returns:
        list[np.ndarray]: 每个元素为 (4,2) float/int 四角（后续会 clip 到图内）。
    """
    ori_h, ori_w = image.shape[:2]  # 原图高宽
    heatmap = det_output_to_heatmap(outputs[0])  # 概率图
    bitmap = (heatmap > DET_BITMAP_THRESH).astype("uint8") * 255  # 二值化

    contours, _ = cv2.findContours(bitmap, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)  # 轮廓
    scale_h, scale_w = ori_h / new_h, ori_w / new_w  # 映射比例
    boxes = []  # 收集四边形
    for cnt in contours:  # 遍历轮廓
        rect = cv2.minAreaRect(cnt)  # 最小外接矩形
        box = cv2.boxPoints(rect)  # 四角（网络尺度）
        box[:, 0] *= scale_w  # 映射回原始 x
        box[:, 1] *= scale_h  # 映射回原始 y
        box = expand_box(box, scale=1.7)  # 外扩便于包含笔画
        box[:, 0] = np.clip(box[:, 0], 0, ori_w - 1)  # 限制在图内
        box[:, 1] = np.clip(box[:, 1], 0, ori_h - 1)
        boxes.append(box)  # 加入列表
    return boxes  # 全部检测框


def expand_box(box, scale=1.5):
    """
    以四边形中心为基准按比例放大四边，减少裁切贴边断字。

    Args:
        box: (4,2) 角点。
        scale: 相对中心的放大倍数（>1 扩大）。

    Returns:
        放大后的 (4,2) int32 角点。
    """
    center = np.mean(box, axis=0)  # 几何中心
    diff = box - center  # 各角相对中心的向量
    expanded_diff = diff * scale  # 缩放向量
    expanded_box = center + expanded_diff  # 新角点
    return expanded_box.astype(np.int32)  # 整数坐标


def get_rotate_crop_image(image: np.ndarray, box: np.ndarray, cls_session: ort.InferenceSession):
    """
    根据检测四边形在原图上做透视变换，拉成水平条带，必要时 90° 旋转与 180° cls 纠正。

    Args:
        image: 完整 BGR 原图。
        box: (4,2) 检测框角点（任意顺序，内部会排序）。
        cls_session: 方向分类会话。

    Returns:
        供 rec_preprocess 使用的 BGR 条带图。
    """
    box = order_box_corners_clockwise(box)  # TL,TR,BR,BL
    img_crop_width = int(
        max(np.linalg.norm(box[0] - box[1]), np.linalg.norm(box[2] - box[3]))  # 上下边较长者为宽
    )
    img_crop_height = int(
        max(np.linalg.norm(box[0] - box[3]), np.linalg.norm(box[1] - box[2]))  # 左右边较长者为高
    )
    img_crop_width = max(img_crop_width, 2)  # 避免 warp 尺寸为 0
    img_crop_height = max(img_crop_height, 2)

    pts_std = np.float32([[0, 0], [img_crop_width, 0], [img_crop_width, img_crop_height], [0, img_crop_height]])  # 目标矩形四角

    M = cv2.getPerspectiveTransform(box, pts_std)  # 单应矩阵
    dst_img = cv2.warpPerspective(
        image,  # 源图
        M,  # 变换
        (img_crop_width, img_crop_height),  # 输出尺寸
        borderMode=cv2.BORDER_REPLICATE,  # 边界复制减少黑边
        flags=cv2.INTER_CUBIC,  # 插值
    )
    dst_img_height, dst_img_width = dst_img.shape[:2]  # 拉直后的高宽
    if dst_img_height >= dst_img_width * 1.5:  # 竖条：先转横（cls 只管 180°）
        dst_img = np.rot90(dst_img)  # 逆时针 90°
    dst_img = apply_textline_orientation(dst_img, cls_session)  # 再判 180°
    return dst_img  # 最终条带

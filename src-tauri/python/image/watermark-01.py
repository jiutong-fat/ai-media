# import datetime
# import sys
# from pathlib import Path

# from utils.device_inventory import prepare_models
# from utils.device_inventory import select_strategy
# import cv2
# from segment_anything import sam_model_registry, SamAutomaticMaskGenerator

# import easyocr
# import numpy as np

# reader = easyocr.Reader(['ch_sim', 'en'], gpu=False)

# _lama_model = None


# def _get_simple_lama():
#     """Big LaMa（simple-lama-inpainting）；首次会下载权重。"""
#     global _lama_model
#     if _lama_model is not None:
#         return _lama_model
#     import torch
#     from simple_lama_inpainting import SimpleLama

#     device = "cuda" if torch.cuda.is_available() else "cpu"
#     _lama_model = SimpleLama(device=device)
#     return _lama_model


# def _lama_output_to_bgr(result) -> np.ndarray:
#     """SimpleLama 可能返回 ndarray(RGB) 或 PIL RGB。"""
#     from PIL import Image

#     if isinstance(result, Image.Image):
#         arr = np.asarray(result.convert("RGB"), dtype=np.uint8)
#     else:
#         arr = np.asarray(result)
#         if arr.dtype != np.uint8:
#             arr = np.clip(arr, 0, 255).astype(np.uint8)
#     if arr.ndim != 3 or arr.shape[2] != 3:
#         raise ValueError("LaMa 输出应为 RGB HxWx3")
#     return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


# def _prepare_inpaint_mask(image: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
#     """返回 (羽化用原掩码 m, 供算法用的收缩掩码 m_in)。"""
#     m = mask.astype(np.uint8)
#     if m.max() <= 1:
#         m = (m * 255).astype(np.uint8)
#     k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
#     m_in = cv2.erode(m, k, iterations=1)
#     if m_in.sum() < 200:
#         m_in = m
#     return m, m_in


# def _inpaint_opencv_weighted(image: np.ndarray, m_in: np.ndarray) -> np.ndarray:
#     """原 TELEA + NS 加权回退。"""
#     pix = int(m_in.sum() // 255)
#     r = max(2, min(5, int(0.0022 * max(image.shape[:2]))))
#     if pix < 8000:
#         r = max(2, r - 1)
#     telea = cv2.inpaint(image, m_in, inpaintRadius=r, flags=cv2.INPAINT_TELEA)
#     ns = cv2.inpaint(image, m_in, inpaintRadius=max(2, r - 1), flags=cv2.INPAINT_NS)
#     return cv2.addWeighted(telea, 0.55, ns, 0.45, 0)


# def imread_unicode(path: str):
#     """Windows 下 cv2.imread 对含中文等非 ASCII 路径常失败，用 imdecode 读取。"""
#     data = np.fromfile(path, dtype=np.uint8)
#     return cv2.imdecode(data, cv2.IMREAD_COLOR)


# def _log(*args: object) -> None:
#     """子进程 stdout 被 Rust pipe 时，Windows 上对 stdout flush 可能 OSError 22，调试输出走 stderr。"""
#     print(*args, file=sys.stderr, flush=True)


# def watermark(path: str):
#     _log("--------------------------------watermark--------------------------------")
#     _log(f"watermark path={path!r}")
#     strategy = select_strategy()
#     _log(f"watermark strategy={strategy!r}")
#     paths = prepare_models()
#     _log(f"watermark paths={paths!r}")
#     image = imread_unicode(path)
#     if image is None:
#         _log(f"无法读取图像: {path!r}（路径含中文时请使用 imread_unicode）")
#         return {"message": "无法读取图像", "path": path}
#     mask_generator = load_sam(paths["sam_vit_b"])
#     _log(f"generate_watermark_mask mask_generator type={type(mask_generator)!r}")
#     mask = generate_watermark_mask(image, mask_generator)
#     _log(f"generate_watermark_mask mask is None={mask is None}")
#     if mask is None:
#         return {"message": "No watermark detected"}
#     result_bgr = inpaint_watermark(image, mask)
#     out_path = save_image_bgr_unicode(path, result_bgr)
#     _log(f"inpaint 已保存: {out_path!r}")
#     return {"message": "Watermark processed", "output_path": out_path}


# def _enhance_for_ocr(bgr: np.ndarray) -> np.ndarray:
#     """水印常偏淡、对比度低，轻微增强有助于 EasyOCR 检出。"""
#     lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
#     l, a, b = cv2.split(lab)
#     clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
#     l2 = clahe.apply(l)
#     return cv2.cvtColor(cv2.merge([l2, a, b]), cv2.COLOR_LAB2BGR)


# # EasyOCR 偏「清晰印刷/场景字」；水印多为半透明/细字/艺术字，阈值过高会全被滤掉
# OCR_MIN_CONFIDENCE = 0.25
# OCR_READTEXT_KWARGS = {
#     "text_threshold": 0.5,
#     "low_text": 0.3,
#     "link_threshold": 0.3,
#     "mag_ratio": 1.2,
#     "paragraph": False,
# }


# def detect_text_boxes(image):
#     """
#     检测图片中的文本框（依赖 OCR；纯图形 Logo 类水印需换分割/检测方案）。
#     """
#     work = _enhance_for_ocr(image)
#     results = reader.readtext(work, **OCR_READTEXT_KWARGS)
#     _log(f"EasyOCR raw count={len(results)}")
#     for i, item in enumerate(results[:12]):
#         bbox, text, prob = item[0], item[1], item[2]
#         _log(f"  [{i}] prob={prob:.3f} text={text!r}")

#     boxes = []
#     for (bbox, text, prob) in results:
#         if prob < OCR_MIN_CONFIDENCE:
#             continue
#         x_min = int(min(p[0] for p in bbox))
#         y_min = int(min(p[1] for p in bbox))
#         x_max = int(max(p[0] for p in bbox))
#         y_max = int(max(p[1] for p in bbox))
#         boxes.append([x_min, y_min, x_max, y_max])
#     _log(f"EasyOCR boxes after prob>={OCR_MIN_CONFIDENCE}: {len(boxes)}")
#     return boxes

# def expand_boxes(boxes, image_shape: tuple[int, int], scale: float = 1.3):
#     """
#     扩展文本框
#     """
#     h, w = image_shape[:2]
#     expanded_boxes = []
#     for x1, y1, x2, y2 in boxes:
#         cx = (x1 + x2) / 2
#         cy = (y1 + y2) / 2
#         bw = int(scale * (x2 - x1))
#         bh = int(scale * (y2 - y1))
#         nx1 = max(0, cx - bw // 2)
#         ny1 = max(0, cy - bh // 2)
#         nx2 = min(w, cx + bw // 2)
#         ny2 = min(h, cy + bh // 2)
#         expanded_boxes.append([nx1, ny1, nx2, ny2])
#     return expanded_boxes

# def sam_on_boxes(mask_generator, image, boxes):
#     masks = []
#     for (x1, y1, x2, y2) in boxes:
#         crop = image[y1:y2, x1:x2]
#         results = mask_generator.generate(crop)

#         for r in results:
#             mask = r['segmentation'].astype(np.uint8)
#             full_mask = np.zeros(image.shape[:2], dtype=np.uint8)
#             full_mask[y1:y2, x1:x2] = mask * 255
#             masks.append(full_mask)
#     return masks

# def select_best_mask(masks):
#     """
#     选择最佳的掩码
#     """
#     if not masks:
#         return None
#     areas = [(mask.sum(), mask) for mask in masks]
#     areas.sort(key=lambda x: x[0])
#     return areas[len(areas)//2][1]


# def _faint_overlay_mask_on_crop(work_bgr: np.ndarray) -> np.ndarray:
#     """
#     浅色半透明叠字：与低频背景相减 + 高频能量，在极小 ROI 内补一层掩码。
#     """
#     lab = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2LAB)
#     L = lab[:, :, 0]
#     ch, cw = L.shape
#     k = max(21, min(61, (min(ch, cw) // 6) | 1))
#     blur = cv2.GaussianBlur(L, (k, k), 0)
#     low = cv2.absdiff(L, blur)
#     lap = np.abs(cv2.Laplacian(L, cv2.CV_64F))
#     lap_u8 = np.clip(lap / (np.percentile(lap, 99.5) + 1e-6) * 255.0, 0, 255).astype(np.uint8)
#     fuse = cv2.max(low, (lap_u8 * 0.45).astype(np.uint8))
#     if not np.any(fuse):
#         return np.zeros_like(L)
#     t = max(5, int(np.percentile(fuse, 92)))
#     _, m = cv2.threshold(fuse, t, 255, cv2.THRESH_BINARY)
#     op = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
#     m = cv2.morphologyEx(m, cv2.MORPH_OPEN, op, iterations=1)
#     m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, op, iterations=1)
#     return m


# def mask_from_corner_roi_sam(image: np.ndarray, mask_generator) -> np.ndarray | None:
#     """
#     通用兜底：右下角带状 ROI 内 SAM + 残差掩码。
#     仅基于几何（常见台标在右下），不做颜色/类别判断。
#     """
#     h, w = image.shape[:2]
#     x0, y0 = int(w * 0.78), int(h * 0.82)
#     x1, y1 = w, h
#     if x1 <= x0 + 12 or y1 <= y0 + 12:
#         return None

#     crop = image[y0:y1, x0:x1]
#     work = _enhance_for_ocr(crop)
#     ch, cw = work.shape[:2]
#     crop_area = float(ch * cw)

#     results = mask_generator.generate(work)
#     _log(f"corner SAM raw masks={len(results)} (ROI {cw}x{ch})")

#     def _sam_layer(relaxed: bool) -> np.ndarray:
#         comb = np.zeros((ch, cw), dtype=np.uint8)
#         cnt = 0
#         r_lo, r_hi = (0.0008, 0.45) if not relaxed else (0.0004, 0.55)
#         for r in sorted(results, key=lambda x: -float(x.get("predicted_iou", 0))):
#             seg = r["segmentation"].astype(np.uint8)
#             area = int(r["area"])
#             r_ratio = area / crop_area
#             if r_ratio < r_lo or r_ratio > r_hi:
#                 continue
#             comb = np.maximum(comb, seg * 255)
#             cnt += 1
#             if cnt >= 12:
#                 break
#         return comb

#     sam_m = _sam_layer(relaxed=False)
#     if sam_m.sum() < 255 * 6:
#         sam_m = _sam_layer(relaxed=True)
#     if sam_m.sum() < 255 * 6:
#         sam_m = np.zeros((ch, cw), dtype=np.uint8)
#         for r in results:
#             seg = r["segmentation"].astype(np.uint8)
#             ar = int(r["area"])
#             rr = ar / crop_area
#             if rr < 0.0003 or rr > 0.5:
#                 continue
#             sam_m = np.maximum(sam_m, seg * 255)

#     res_m = _faint_overlay_mask_on_crop(work)
#     combined = cv2.bitwise_or(sam_m, res_m)

#     cap = int(crop_area * 0.28 * 255)
#     if combined.sum() > cap:
#         _log("corner mask over cap, shrink by eroding")
#         ek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
#         for _ in range(20):
#             if combined.sum() <= cap or combined.sum() == 0:
#                 break
#             combined = cv2.erode(combined, ek, iterations=1)

#     if combined.sum() < 255 * 6:
#         _log("corner: empty after combine/cap")
#         return None

#     full = np.zeros(image.shape[:2], dtype=np.uint8)
#     full[y0:y1, x0:x1] = combined

#     k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
#     full = cv2.morphologyEx(full, cv2.MORPH_CLOSE, k3, iterations=1)
#     full = cv2.dilate(full, k3, iterations=1)
#     _log(f"corner final mask_pixels={int(full.sum() // 255)}")
#     return full


# def generate_watermark_mask(image, mask_generator):
#     """OCR → SAM；无可靠框时用右下角 ROI 兜底。"""
#     boxes = detect_text_boxes(image)
#     _log(f"boxes={boxes!r}")
#     if boxes:
#         expanded = expand_boxes(boxes, image.shape)
#         masks = sam_on_boxes(mask_generator, image, expanded)
#         mask = select_best_mask(masks)
#         if mask is not None and mask.sum() >= 255 * 6:
#             return mask
#         _log("OCR 有框但 SAM 掩码无效，改用右下角 ROI")

#     _log("使用右下角 ROI 兜底")
#     return mask_from_corner_roi_sam(image, mask_generator)

# def load_sam(path):
#     sam = sam_model_registry["vit_b"](checkpoint=path)
#     sam.to("cpu")
#     return SamAutomaticMaskGenerator(sam)

# def inpaint_watermark(image: np.ndarray, mask: np.ndarray) -> np.ndarray:
#     """
#     优先使用 Big LaMa（simple-lama-inpainting）；失败或未安装时回退 TELEA+NS + 边缘羽化。
#     需安装: pip install simple-lama-inpainting
#     """
#     m, m_in = _prepare_inpaint_mask(image, mask)
#     inp: np.ndarray | None = None
#     try:
#         lama = _get_simple_lama()
#         rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
#         raw = lama(rgb, m_in)
#         inp = _lama_output_to_bgr(raw)
#     except ImportError as e:
#         _log(f"未安装 simple-lama-inpainting，使用 OpenCV inpaint: {e!r}")
#     except Exception as e:
#         _log(f"LaMa inpaint 失败，回退 OpenCV: {e!r}")
#     if inp is None:
#         inp = _inpaint_opencv_weighted(image, m_in)

#     _d = int(min(image.shape[:2]) * 0.018)
#     bk = max(5, min(31, _d))
#     if bk % 2 == 0:
#         bk += 1
#     alpha = cv2.GaussianBlur(m.astype(np.float32), (bk, bk), 0) / 255.0
#     alpha = np.clip(alpha[..., None] * 1.12, 0.0, 1.0)
#     out = (inp.astype(np.float32) * alpha + image.astype(np.float32) * (1.0 - alpha)).astype(np.uint8)
#     return out


# def save_image_bgr_unicode(src_path: str, bgr: np.ndarray) -> str:
#     """与 imread_unicode 对称，支持中文路径。"""
#     p = Path(src_path)
#     suffix = p.suffix.lower()
#     if suffix not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
#         suffix = ".png"
#     date = datetime.now().strftime("%Y%m%d%H%M%S")
#     out = p.with_name(f"{p.stem}_nowm_{date}{suffix}")
#     ext = ".jpg" if suffix in (".jpg", ".jpeg") else suffix
#     ok, buf = cv2.imencode(ext, bgr)
#     if not ok:
#         raise RuntimeError("cv2.imencode 失败")
#     buf.tofile(str(out))
#     return str(out.resolve())
# 去水印流程说明（`watermark.py`）

本文档归纳当前实现：每条链路在做什么、各函数职责，以及所用库的分工。对应源码：`watermark.py`。

---

## 整体流程（`watermark`）

1. 通过 `select_strategy()`、`prepare_models()`（在 `utils.device_inventory`）拿到设备策略和 **SAM** 权重路径。
2. `imread_unicode` 读入 BGR 图（兼容中文路径）。
3. `load_sam` 加载 **Segment Anything**，得到 `SamAutomaticMaskGenerator`。
4. `generate_watermark_mask`：先用 **OCR 框 + SAM** 找水印区域；不行再用**右下角 ROI + SAM + 残差掩码**兜底。
5. `inpaint_watermark`：在掩码区域做 **OpenCV 修复**并做边缘羽化。
6. `save_image_bgr_unicode`：写出 `原名_nowm` + 原扩展名（同样兼容中文路径）。

---

## 各函数在做什么

| 函数 | 作用 |
|------|------|
| `imread_unicode` | 用 `np.fromfile` + `cv2.imdecode` 读图，避免 Windows 下 `imread` 对非 ASCII 路径失败。 |
| `_log` | 调试信息打到 **stderr**，避免 stdout 被管道时 flush 报错。 |
| `_enhance_for_ocr` | **LAB + CLAHE** 提亮 L 通道，让淡水印更容易被 OCR 检出。 |
| `detect_text_boxes` | **EasyOCR** 检字，按置信度过滤，输出轴对齐矩形框列表。 |
| `expand_boxes` | 以框中心为基准**放大**裁剪区域（默认 1.3 倍），给 SAM 更多上下文。 |
| `sam_on_boxes` | 对每个扩框区域裁剪，`mask_generator.generate` 得到多块分割，再拼回全图掩码列表。 |
| `select_best_mask` | 在多个掩码里按**面积排序取中位数**，避免特别大或特别小的误检。 |
| `_faint_overlay_mask_on_crop` | 针对**半透明叠字**：L 通道与低频背景的差分 + **Laplacian** 高频，融合后阈值 + **开闭运算**得到补充掩码。 |
| `mask_from_corner_roi_sam` | **兜底**：取图像右下带状 ROI（约 78%～100% 宽、82%～100% 高），SAM 多掩码按面积比例与 IoU 筛选合并；再与 `_faint_overlay_mask_on_crop` **按位或**合并；面积过大则**腐蚀**到约 ROI 的 28% 以内；最后轻微闭运算 + 膨胀，贴回全图。 |
| `generate_watermark_mask` | 主路径：**OCR → expand → sam_on_boxes → select_best_mask**；掩码太弱则走 `mask_from_corner_roi_sam`。 |
| `load_sam` | 注册表取 **vit_b**，加载 checkpoint 到 **CPU**，构造自动掩码生成器。 |
| `inpaint_watermark` | 掩码轻微**腐蚀**（可选回退）；按图像尺寸定 `inpaintRadius`；分别 **INPAINT_TELEA** 与 **INPAINT_NS**，再 **addWeighted** 混合；用掩码的 **GaussianBlur** 做 **alpha 羽化**，把修复结果与原图混合，减轻硬边。 |
| `save_image_bgr_unicode` | `cv2.imencode` + `tofile` 写入磁盘，扩展名规则与读入对称。 |

---

## 使用的库分别负责什么

- **`opencv-python`（`cv2`）**  
  图像读写（`imdecode` / `imencode` / `tofile`）、颜色空间（BGR↔LAB）、**CLAHE**、高斯模糊、**Laplacian**、阈值与形态学、**inpaint（TELEA / NS）**、掩码的与/或/腐蚀/膨胀/加权混合等，几乎全部像素级处理都在这里。

- **`numpy`（`np`）**  
  数组表示图像与掩码，以及 `fromfile`、统计分位数、类型转换等。

- **`easyocr`**  
  场景文字检测与识别，用来**定位可能是水印的文字框**（纯图形 Logo 没有字时这条会弱，依赖右下角兜底）。

- **`segment_anything`（Meta SAM）**  
  `sam_model_registry` + `SamAutomaticMaskGenerator`：在裁剪/ROI 上**自动产生多块分割掩码**，用来圈定「要抹掉」的区域，不依赖固定水印模板。

- **`pathlib.Path`**  
  仅用于输出路径拼接（`stem_nowm` 等）。

- **`sys`**  
  给 `_log` 指定 stderr。

- **`utils.device_inventory`**（项目内其它模块）  
  `prepare_models()` / `select_strategy()`：准备模型路径、选择运行策略（日志里会打印），具体逻辑在该模块中。

---

## 一句话概括

当前方案是 **EasyOCR 定位文字 → SAM 在扩框/右下 ROI 上分割出水印形状 → OpenCV 双算法 inpaint + 羽化混合**；半透明字在角点兜底里还会用 **L 通道残差 + 边缘** 补一层掩码。

**局限**：纯图形、且不在右下的水印仍可能漏检，这是方法本身的局限。

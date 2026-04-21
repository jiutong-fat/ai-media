from utils.enum import ModeLevel
MODEL_REGISTRY = {
    "ORC": {
        ModeLevel.HIGH: {
            "det": "ch_PP-OCRv5_det_server.onnx",
            "rec": "ch_PP-OCRv5_rec_server.onnx",
            "cls": "ch_PP-LCNet_x1_0_textline_ori_cls_server.onnx",
            "text": "server_ppocrv5_dict.txt"
        },
        ModeLevel.MEDIUM: {
            "det": "ch_PP-OCRv5_det_server.onnx",
            "rec": "ch_PP-OCRv5_rec_server.onnx",
            "cls": "ch_PP-LCNet_x1_0_textline_ori_cls_server.onnx",
            "text": "server_ppocrv5_dict.txt"
        },
        ModeLevel.LOW: {
            "det": "ch_PP-OCRv5_det_micro.onnx",
            "rec": "ch_PP-OCRv5_rec_micro.onnx",
            "cls": "ch_PP-LCNet_x0_25_textline_ori_cls_mobile.onnx",
            "text": "mobile_ppocrv5_dict.txt"
        },
    }
}

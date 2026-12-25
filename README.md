# SpectraTag

[下载字母码与 A4 打印](https://ceoifung.github.io/spectratag/) · [选择 Python Wheel](https://ceoifung.github.io/spectratag/#wheels) · [全部发行版本](https://github.com/ceoifung/spectratag/releases)

每个码表示一个字母。大写 A–Z 对应 1–26，小写 a–z 对应 27–52。黑白和彩色样张均使用公开测试种子 `sample-secret`。

## 安装

在目标设备查看系统、处理器架构和 Python 版本。Windows 请把 `python3` 换成 `python`。

```sh
python3 -c "import platform,sys; print(platform.system(), platform.machine(), sys.version.split()[0])"
```

前往 [Wheel 下载页](https://ceoifung.github.io/spectratag/#wheels) 选择环境，复制含 SHA-256 的安装命令。也可以下载 .whl 后执行 `python3 -m pip install 文件名.whl`。请使用 64 位标准 CPython。Python 3.6 可先执行 `python3 -m pip install --upgrade pip==21.3.1`。

| 平台 | 架构 | 目标 CPython |
| --- | --- | --- |
| Windows | x86-64（AMD64） | 3.6–3.15 |
| Ubuntu 18.04–26.04 | x86-64、ARM64（aarch64） | 3.6–3.15 |

例如，在 Ubuntu ARM64 的 Python 3.10.12 环境中，选择 Linux ARM64 和 Python 3.10。

## Python 调用示例

将 [黑白 A 码图](https://ceoifung.github.io/spectratag/markers/mono-01-A.png) 保存为 `mono-01-A.png`，在图片所在目录运行示例。[使用帮助](https://ceoifung.github.io/spectratag/#help) 中可以复制代码或下载各个脚本。

### 直接传入图片路径

**`read_file.py`**

```python
from spectratag_cpp import Decoder

decoder = Decoder("sample-secret")
hits = decoder.decode_file("mono-01-A.png")
if not hits:
    print("未识别到码")
for hit in hits:
    print(hit.letter, hit.payload)
```

示例图片会输出 `A 1`。返回值是列表，每个元素对应一个码，未识别到码时返回空列表。

### 用 OpenCV 读取图片并解码

先在同一个 Python 环境中安装 OpenCV。已有 `cv2` 时可以跳过。

```sh
python3 -m pip install opencv-python
```

**`opencv_image.py`**

```python
import cv2
from spectratag_cpp import Decoder, draw_detections

image = cv2.imread("mono-01-A.png", cv2.IMREAD_COLOR)
if image is None:
    raise SystemExit("读取图片失败，请检查文件路径")

decoder = Decoder("sample-secret")
hits = decoder.decode_image(image)
if not hits:
    print("未识别到码")
for hit in hits:
    x, y = hit.corners.mean(axis=0)
    print(f"字母 {hit.letter}，编号 {hit.payload}，中心约 ({x:.1f}, {y:.1f})")

result = draw_detections(image, hits)
if not cv2.imwrite("result.png", result):
    raise SystemExit("保存图片失败，请检查写入权限")
```

`result.png` 会标出识别框和编号。图像可以是 NumPy `uint8` 灰度、BGR 或 BGRA 数组。OpenCV 读入的 BGR 图像可直接传入。

- `hit.letter` 为区分大小写的单个字母，非字母编号返回 `None`。
- `hit.payload` 为数字编号。
- `hit.corners` 为四个角的像素坐标，形状为 `(4, 2)`。示例取四角均值估算中心，坐标原点在图片左上角。
- `hit.to_dict()` 将单个识别结果转为字典。

### 只识别一次并获取字典

**`decode_once.py`**

```python
import cv2
from spectratag_cpp import decode_image

image = cv2.imread("mono-01-A.png")
if image is None:
    raise SystemExit("读取图片失败，请检查文件路径")

hits = decode_image(image, "sample-secret")
print([hit.to_dict() for hit in hits])
```

### 实时识别摄像头画面

在有桌面环境的电脑上运行。默认打开摄像头 0，按 Q 或 Esc 退出。连续识别时复用同一个 `Decoder`。

**`camera.py`**

```python
import cv2
from spectratag_cpp import Decoder, draw_detections

decoder = Decoder("sample-secret")
cap = cv2.VideoCapture(0)
try:
    if not cap.isOpened():
        raise SystemExit("无法打开摄像头")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        hits = decoder.decode_image(frame)
        result = draw_detections(frame, hits)
        for hit in hits:
            x, y = map(int, hit.corners.mean(axis=0))
            label = hit.letter or str(hit.payload)
            cv2.circle(result, (x, y), 4, (0, 0, 255), -1)
            cv2.putText(result, f"{label} ({x}, {y})", (x + 8, y),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        cv2.imshow("SpectraTag", result)
        if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
            break
finally:
    cap.release()
    cv2.destroyAllWindows()
```

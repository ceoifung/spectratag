# SpectraTag

方形视觉标记。黑框用来定位，中间的黑白块编码一个 0–65535 的整数，外环上的颜色点做一次核对。生成和解码都要提供同一把种子。

定位方式来自 ArUco：黑框、四边形轮廓、透视拉正、按网格采样。数据方式来自二维码：GF(16) 上的 Reed–Solomon，再加 CRC-8。图案不是 AprilTag、ArUco 或二维码，这两种检测器不会返回任务号。

## 标记长什么样

黑框外面还有一圈白边，裁贴纸的时候要留着。白边里面是黑框，黑框里面是一圈白环，白环上有 4 个方向色块和 8 个颜色点，最里面是 8×8 的黑白数据。

![结构说明](samples/layout.png)

四角方向色是固定的，光线好的时候可以用来判断哪边朝上：

- 左上绿，右上黄，左下青，右下品红

这四个颜色不参与数据。数据区右下角那个 2×2 是固定的校准图案（黑白、白黑），用来确认网格没有采歪。其余 15 个 2×2 块才是码字。一个 2×2 块是一个半字节。

示例任务号 42，种子是 `sample-secret`，这张图可以按同样的参数重新画出来。

![任务号 42](samples/marker_0042.png)

透视和杂乱背景里，解码给出的四个角是黑框外角，顺序是标记自身的左上、右上、右下、左下。黑框边长是 12 个模块。

![合成场景里的检测](samples/demo_detected.png)

## 编码

```text
任务号            16 位整数，0..65535
CRC-8             对 b"ST1" 和任务号计算，多项式 0x07
6 个半字节        任务号 2 字节 + CRC 1 字节
RS(15, 6)         GF(16)，9 个校验半字节，最多纠正 4 个符号错误
种子              每个半字节做异或、镜像、旋转，再放进 15 个块里的某一个
颜色              HMAC-SHA256 的前 16 位，写成环上 8 个色点
```

半字节按块放置。污损的是一整块时，Reed–Solomon 只花掉 1 个纠错名额。

颜色不参与纠错。它只核对这串比特是不是用这把种子编出来的。灰度照片或严重偏色时，几何层照样给出任务号，`color_verified` 为 `null`。调用方自己决定这种结果算不算数。

## 解码

1. 灰度、自适应阈值和 Otsu，保留凸四边形。
2. 白贴纸和里面的黑框都会被找到。两者中心接近、边长不同，都会留下来。
3. 透视变换到正方形，每个模块只取中心一小块的中位数。
4. 黑框和旁边的白环做局部阈值，减轻侧光和渐变。
5. 把采样网格转 4 个方向。校准图案和 CRC 决定哪一个方向是正的。
6. 用种子把 15 个半字节取回来，做 Reed–Solomon 译码，再核对 CRC。
7. 若颜色点仍然饱和，再核对 16 位 MAC。

译码在 4 个符号错误以内是唯一的。第 5 个数据块被涂掉时，结果是拒绝。种子不同时同样解不出来。

几何层在灰度、侧光和轻度模糊下仍然能出号。环上的颜色是第二层核对，颜色读不准时可以只用几何结果。

## 网页

生成页面在 [https://ceoifung.github.io/spectratag/](https://ceoifung.github.io/spectratag/)。填写种子和任务号就能预览、下载单张 PNG、打印页和压缩包。生成在浏览器里完成，种子不会上传。网页画出的图和 Python 包画出的是同一套像素。

推到 `main` 之后，GitHub Actions 会跑测试，并重新发布这个页面。

改页面时在本机：

```bash
cd web
npm install
npm run dev
```

开发服务器在 `http://127.0.0.1:4731`。`npm run check:codec` 会对照 Python 包，确认网页生成的网格和像素一致，并且 Python 解码器能读回任务号。

## 安装和命令

需要 Python 3.10 以上。

```bash
pip install "spectratag @ git+https://github.com/ceoifung/spectratag.git"
```

已经克隆到本机时：

```bash
python -m venv .venv
source .venv/bin/activate
pip install .
spectratag selftest
```

`pip install -r requirements.txt` 只装依赖，不注册 `spectratag` 命令。要命令和 `import spectratag`，用上面的 `pip install .`。

生成一张并解码：

```bash
python -m spectratag generate --id 42 --seed 'your-seed' -o marker.png
python -m spectratag decode marker.png --seed 'your-seed'
```

一次生成多张。默认文件名不含任务号，对照表由 `--manifest` 写成 CSV：

```bash
python -m spectratag generate \
  --ids 1-16 --seed 'your-seed' \
  --out-dir print/ --manifest map.csv
```

把多张排成一页。`--labels` 会在每张下面印出任务号：

```bash
python -m spectratag sheet --ids 1-6 --seed 'your-seed' -o sheet.png
python -m spectratag sheet --ids 1-6 --seed 'your-seed' --labels -o sheet-labeled.png
```

`--draw out.png` 会把黑框和任务号画回原图。`--json` 给程序读。解不到标记时进程返回 1。

Python：

```python
from spectratag import decode_image, generate_marker

marker = generate_marker(42, seed="your-seed", module_px=32)
for det in decode_image(marker, seed="your-seed"):
    print(det.payload, det.corners.tolist(), det.color_verified)
```

`corners` 是黑框外角，顺序为标记自身的左上、右上、右下、左下，单位是像素。做 `solvePnP` 时，对应的物体坐标是边长为 `12 * 模块毫米` 的正方形。

跑测试：

```bash
pip install pytest
pytest
```

`python examples/quickstart.py` 会在当前目录写一张 `marker.png` 并打印任务号。

## 合成照片上的结果

`python -m spectratag selftest` 在下面这些情况里都能得到原来的任务号：四个朝向、灰度、偏暗、偏亮、JPEG 质量 40、高斯模糊、横向渐变、运动模糊、像素噪声、透视、深色背景、一页 6 个码、同时两个码，以及涂掉 3 个或 4 个数据块。种子不同时会被拒绝。涂掉 5 个数据块时拒绝，不返回另一个号。空白图和随机噪声图不会解出标记。

这些是合成照片。换一台相机或一种打印材料时，先拍一张打印件再跑 `decode`。

## 打印

- 黑框 12 个模块。模块取 8 mm 时，黑框约 96 mm，加上白边贴纸约 112 mm。
- 画面里的黑框建议至少约 100 像素。再小，模糊之后中心采样会采到边上。
- 白边留下。黑框如果直接贴在深色背景上，轮廓会和背景粘在一起。
- 哑光覆膜，避开正对灯管的高光。
- 颜色只做核对。几何层已经给出任务号时，白平衡偏差不会改掉这个整数。

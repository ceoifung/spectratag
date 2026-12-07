# SpectraTag

给机器人比赛用的视觉标记。方块能被摄像头找到，任务号只有持有种子的程序能读出来。

现成的 AprilTag、ArUco、二维码都不能直接用：字典和定位图案是公开的，别人拍一张照片就能解。SpectraTag 把这两类码拆开重做。

- **定位**沿用 ArUco：黑框、四边形轮廓、透视拉正、按网格采样。这一层可以公开，任何队都可以自己找标记、估位姿。
- **数据**沿用二维码：GF(16) 上的 Reed–Solomon，再加 CRC-8。一个 2×2 黑白块是一个半字节。最多 4 个这样的块被污损，任务号仍然唯一。
- **锁**是种子。它决定半字节放到哪一块、块内是否旋转或镜像、异或掩码，以及环上颜色代表哪两个比特。没有种子，格子里的黑白图案对不上任务号。

标准 ArUco 字典和 OpenCV 的二维码检测器读不出这个任务号。几何层在灰度、侧光和轻度模糊下仍然能出号；环上的颜色是第二道确认，灯光差时可以不用它。

## 怎么选方案

| 方案 | 什么时候用 | 这里为什么没把它当主方案 |
| --- | --- | --- |
| 方块码 + 颜色确认（本仓库） | 学生赛、中型赛，要能生成、能用 OpenCV 解、现场坏了能看出来 | 这就是下面这套 |
| 同心环几何码 | 只需要很少几个比特，而且非常在意圆心的亚像素精度 | 环段在打印和模糊时容易粘连，塞不下带纠错的任务号 |
| 神经网络把比特画成纹理 | 希望人眼完全看不出这是码 | 要采集打印再拍摄的数据，现场解错了很难查 |
| 红外 / 紫外油墨 | 商业赛，预算够，可以配专用灯 | 成本高，学生赛用不上 |

## 标记长什么样

黑框外面还有一圈白边，裁贴纸的时候要留着。白边里面是黑框，黑框里面是一圈白环，白环上有 4 个方向色块和 8 个颜色校验点，最里面是 8×8 的黑白数据。

![结构说明](samples/layout.png)

四角方向色是固定的，用来在光线好的时候判断哪边朝上：

- 左上绿，右上黄，左下青，右下品红

这四个颜色不参与数据。数据区右下角那个 2×2 是固定的校准图案（黑白、白黑），用来确认网格没有采歪。其余 15 个 2×2 块才是码字。

示例任务号 42，种子是公开的 `sample-secret`，只为了让这张图能被复现。比赛请换自己的种子。

![任务号 42](samples/marker_0042.png)

透视和杂乱背景里，解码给出的四个角是**黑框外角**，顺序是标记自身的左上、右上、右下、左下。黑框边长是 12 个模块。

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

半字节按块放置，而不是把 64 个比特打散。污损的是一整块时，Reed–Solomon 只花掉 1 个纠错名额。打散之后，同一块污损会同时打坏很多符号。

颜色不参与纠错。它只回答“这串比特是不是用这把种子编出来的”。灰度照片或严重偏色时，几何层照样给出任务号，`color_verified` 为 `null`。调用方自己决定这种结果算不算数。

## 解码

1. 灰度、自适应阈值和 Otsu，保留凸四边形。
2. 白贴纸和里面的黑框都会被找到。两者中心接近、边长不同，都会留下来。
3. 透视变换到正方形，每个模块只取中心一小块的中位数。
4. 黑框和旁边的白环做局部阈值，减轻侧光和渐变。
5. 把采样网格转 4 个方向。校准图案和 CRC 决定哪一个方向是正的。
6. 用种子把 15 个半字节取回来，做 Reed–Solomon 译码，再核对 CRC。
7. 若颜色点仍然饱和，再核对 16 位 MAC。

译码在 4 个符号错误以内是唯一的。第 5 个数据块被涂掉时，结果是拒绝，而不是另编一个任务号。错误种子同样解不出来。

## 公开什么，保密什么

比赛规则可以写：场上有视觉标记，机器人需要识别它并解出任务号。不必公开种子，也不必把这个仓库发给参赛队。

| 可以写进规则 | 只留在裁判机 |
| --- | --- |
| 有方形标记，要解出一个整数任务号 | 种子 |
| 允许任何设备参赛，自己实现识别 | 半字节的置换、掩码、块内变换 |
| 位姿可以用黑框四角来做 | 颜色和两个比特的对应关系 |

这不是密码学签名。队伍如果拿到解码程序，或者拿到足够多的“照片 ↔ 官方任务号”对照，有机会把置换反推出来。它挡住的是另一件事：拍到照片之后，用现成的 ArUco 或二维码库直接读出任务号。

现场打印用 `--opaque`，文件名里不含任务号。`--manifest` 生成的对照表和带 `--labels` 的裁判页不要发出去。`samples/` 里的图用的是演示种子 `sample-secret`。

## 网页

`web/` 是一个静态页面。打开之后填写种子和任务号，就能预览、下载单张 PNG、打印页和压缩包。生成在浏览器里完成，种子不会上传。网页画出的图和 Python 包画出的是同一套像素，这个包能解码网页下载的图。

```bash
cd web
npm install
npm run dev
```

开发服务器在 `http://127.0.0.1:4731`。推到 `main` 后，GitHub Actions 会跑测试，并把静态页面发布到 GitHub Pages。

`npm run check:codec` 会对照 Python 包，确认网页生成的网格和像素一致，并且 Python 解码器能读回任务号。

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

生成一张：

```bash
python -m spectratag generate --id 42 --seed 'your-seed' -o marker.png
python -m spectratag decode marker.png --seed 'your-seed'
```

一批比赛用的码。文件名不含任务号，对照表自己收好：

```bash
python -m spectratag generate \
  --ids 1-16 --seed 'your-seed' \
  --out-dir print/ --manifest referee/map.csv
```

无任务号的场地图，以及带任务号的裁判页：

```bash
python -m spectratag sheet --ids 1-6 --seed 'your-seed' -o field.png
python -m spectratag sheet --ids 1-6 --seed 'your-seed' --labels -o referee.png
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

`python -m spectratag selftest` 在下面这些情况里都能得到原来的任务号：四个朝向、灰度、偏暗、偏亮、JPEG 质量 40、高斯模糊、横向渐变、运动模糊、像素噪声、透视、深色背景、一页 6 个码、同时两个码，以及涂掉 3 个或 4 个数据块。错误种子会被拒绝。涂掉 5 个数据块时拒绝，不返回另一个号。空白图和随机噪声图不会解出标记。

这些是合成照片，不是打印后再用比赛相机拍的。正式使用前用那台相机拍一张打印件，再跑 `decode`。

## 打印和现场

- 黑框 12 个模块。模块取 8 mm 时，黑框约 96 mm，加上白边贴纸约 112 mm。
- 画面里的黑框建议至少约 100 像素。再小，模糊之后中心采样会采到边上。
- 白边留下。黑框如果直接贴在深色地面上，轮廓会和地面粘在一起。
- 哑光覆膜，避开正对灯管的高光。
- 颜色只做确认。几何层已经给出任务号时，不要因为白平衡偏了就丢掉结果，除非赛规要求 `color_verified` 必须为真。
- 种子和对照表只放裁判用的电脑。

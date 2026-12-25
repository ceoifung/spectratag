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

## 识别一张图片

将 [黑白 A 码图](https://ceoifung.github.io/spectratag/markers/mono-01-A.png) 保存到当前目录，运行以下示例。

```python
from spectratag_cpp import Decoder

decoder = Decoder("sample-secret")
for hit in decoder.decode_file("mono-01-A.png"):
    print(hit.letter, hit.payload, hit.corners.mean(axis=0))
```

`decode_file` 和 `decoder.decode_image(frame)` 均返回检测结果列表。无匹配时返回空列表。相机帧支持 NumPy uint8 灰度、BGR 或 BGRA 图像。连续识别时复用同一个解码器。读取相机才需要单独安装 opencv-python。

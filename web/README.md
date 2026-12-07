# SpectraTag 网页

页面在 [https://ceoifung.github.io/spectratag/](https://ceoifung.github.io/spectratag/)。种子留在浏览器里，预览和下载的 PNG 与仓库里的 Python 包使用同一套像素。

改这个页面时：

```bash
npm install
npm run dev
```

开发服务器在 `http://127.0.0.1:4731`。`npm run build` 把静态页面写到 `out/`。`npm run check:codec` 对照 Python 包，确认网格、像素和解码结果一致。

安装和解码说明在仓库根目录的 README。

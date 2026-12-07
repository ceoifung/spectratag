"use client";

import { useEffect, useState } from "react";
import { Download, Eye, EyeOff, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MarkerError, buildModules, opaqueName, parseIds } from "@/lib/spectratag/codec";
import { canvasToBlob, drawMarker, drawSheet } from "@/lib/spectratag/paint";
import { zipStore } from "@/lib/spectratag/zip";

type Mode = "one" | "batch";

type Ready = {
  ids: number[];
  modules: string[][][];
  previewUrl: string;
  sheetUrl: string;
};

const INSTALL_GIT = 'pip install "spectratag @ git+https://github.com/<用户名>/<仓库名>.git"';
const INSTALL_LOCAL = "pip install .";

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function Generator() {
  const [seed, setSeed] = useState("sample-secret");
  const [showSeed, setShowSeed] = useState(false);
  const [mode, setMode] = useState<Mode>("one");
  const [payload, setPayload] = useState("42");
  const [batch, setBatch] = useState("1-6");
  const [modulePx, setModulePx] = useState(28);
  const [quiet, setQuiet] = useState(1);
  const [columns, setColumns] = useState(3);
  const [labels, setLabels] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [ready, setReady] = useState<Ready | null>(null);
  const [selected, setSelected] = useState(0);
  const [copied, setCopied] = useState("");
  const summary = !ready
    ? ""
    : ready.ids.length === 1
      ? `任务号 ${ready.ids[0]}`
      : `${ready.ids.length} 张`;

  async function generate() {
    setError("");
    setWorking(true);
    try {
      const ids = mode === "one" ? parseIds(payload) : parseIds(batch);
      const modules = await Promise.all(ids.map((id) => buildModules(id, seed.trim())));
      const preview = drawMarker(modules[0], modulePx, quiet);
      const sheet = drawSheet(
        ids.map((id, index) => ({ payload: id, modules: modules[index] })),
        modulePx,
        quiet,
        Math.min(columns, ids.length),
        labels,
      );
      setSelected(0);
      setReady({
        ids,
        modules,
        previewUrl: preview.toDataURL("image/png"),
        sheetUrl: sheet.toDataURL("image/png"),
      });
    } catch (caught) {
      setReady(null);
      setError(caught instanceof MarkerError || caught instanceof Error ? caught.message : "生成失败");
    } finally {
      setWorking(false);
    }
  }

  async function downloadOne() {
    if (!ready) return;
    const index = Math.min(selected, ready.ids.length - 1);
    const canvas = drawMarker(ready.modules[index], modulePx, quiet);
    const blob = await canvasToBlob(canvas);
    const id = ready.ids[index];
    saveBlob(blob, `marker_${String(id).padStart(5, "0")}.png`);
  }

  function downloadSheet() {
    if (!ready) return;
    const anchor = document.createElement("a");
    anchor.href = ready.sheetUrl;
    anchor.download = labels ? "referee_sheet.png" : "field_sheet.png";
    anchor.click();
  }

  async function downloadZip() {
    if (!ready) return;
    setWorking(true);
    try {
      const files: Array<{ name: string; data: Uint8Array }> = [];
      const rows = ["filename,payload,module_px"];
      for (let index = 0; index < ready.ids.length; index++) {
        const id = ready.ids[index];
        const name = await opaqueName(seed.trim(), id);
        const canvas = drawMarker(ready.modules[index], modulePx, quiet);
        const blob = await canvasToBlob(canvas);
        files.push({ name, data: new Uint8Array(await blob.arrayBuffer()) });
        rows.push(`${name},${id},${modulePx}`);
      }
      files.push({
        name: "manifest.csv",
        data: new TextEncoder().encode(`${rows.join("\n")}\n`),
      });
      saveBlob(zipStore(files), "spectratag-markers.zip");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "打包失败");
    } finally {
      setWorking(false);
    }
  }

  async function copyText(text: string, key: string) {
    await navigator.clipboard.writeText(text);
    setCopied(key);
    window.setTimeout(() => setCopied(""), 1600);
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-4 py-8 sm:px-6 lg:py-12">
      <header className="flex flex-col gap-4 border-b border-border pb-6">
        <div className="flex items-center gap-3">
          <span className="flex gap-1" aria-hidden>
            <i className="size-3 bg-[#18aa18]" />
            <i className="size-3 bg-[#e6d218]" />
            <i className="size-3 bg-[#18c8dc]" />
            <i className="size-3 bg-[#be18c8]" />
          </span>
          <p className="font-heading text-sm tracking-[0.18em] text-muted-foreground uppercase">
            SpectraTag
          </p>
        </div>
        <div className="max-w-2xl">
          <h1 className="font-heading text-4xl leading-tight text-balance sm:text-5xl">
            生成比赛标记，下载后直接打印
          </h1>
          <p className="mt-3 text-base leading-7 text-muted-foreground">
            填入种子和任务号，页面在这台浏览器里画出码。种子不会上传。机器人上安装同一个
            Python 包，用同一把种子解码。
          </p>
        </div>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <form
          className="flex flex-col gap-5 rounded-2xl border border-border bg-card p-5"
          onSubmit={(event) => {
            event.preventDefault();
            void generate();
          }}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="seed">种子</Label>
            <div className="flex gap-2">
              <Input
                id="seed"
                type={showSeed ? "text" : "password"}
                autoComplete="off"
                value={seed}
                onChange={(event) => setSeed(event.target.value)}
                className="h-10"
              />
              <Button
                type="button"
                variant="outline"
                size="icon"
                className="size-10"
                onClick={() => setShowSeed((value) => !value)}
                aria-label={showSeed ? "隐藏种子" : "显示种子"}
              >
                {showSeed ? <EyeOff /> : <Eye />}
              </Button>
            </div>
            <p className="text-xs leading-5 text-muted-foreground">
              演示种子是 sample-secret。正式比赛请换成只有裁判知道的字符串。
            </p>
          </div>

          <div className="flex flex-col gap-2">
            <Label>任务号</Label>
            <div className="grid grid-cols-2 gap-2">
              <Button
                type="button"
                variant={mode === "one" ? "default" : "outline"}
                onClick={() => setMode("one")}
              >
                一张
              </Button>
              <Button
                type="button"
                variant={mode === "batch" ? "default" : "outline"}
                onClick={() => setMode("batch")}
              >
                一批
              </Button>
            </div>
            {mode === "one" ? (
              <Input
                inputMode="numeric"
                aria-label="单个任务号"
                value={payload}
                onChange={(event) => setPayload(event.target.value)}
                className="h-10"
              />
            ) : (
              <Input
                aria-label="一批任务号"
                value={batch}
                onChange={(event) => setBatch(event.target.value)}
                placeholder="1-12 或 1,4,9"
                className="h-10"
              />
            )}
            <p className="text-xs leading-5 text-muted-foreground">
              一次最多 36 张。范围用减号，多段用逗号。
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-2">
              <Label htmlFor="module">模块像素 {modulePx}</Label>
              <input
                id="module"
                type="range"
                min={12}
                max={48}
                value={modulePx}
                onChange={(event) => setModulePx(Number(event.target.value))}
                className="accent-primary"
              />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="columns">每行 {columns} 张</Label>
              <input
                id="columns"
                type="range"
                min={1}
                max={4}
                value={columns}
                onChange={(event) => setColumns(Number(event.target.value))}
                className="accent-primary"
              />
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="quiet">白边 {quiet} 个模块</Label>
            <input
              id="quiet"
              type="range"
              min={1}
              max={2}
              value={quiet}
              onChange={(event) => setQuiet(Number(event.target.value))}
              className="accent-primary"
            />
          </div>

          <label className="flex items-start gap-3 text-sm leading-6">
            <Checkbox
              className="mt-1"
              checked={labels}
              onCheckedChange={(value) => setLabels(value === true)}
            />
            <span>
              在打印页上印出任务号。
              <span className="block text-muted-foreground">这张图只留给裁判，不要贴到场上。</span>
            </span>
          </label>

          {error ? (
            <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {error}
            </p>
          ) : null}

          <Button type="submit" size="lg" className="h-10" disabled={working}>
            {working ? <Loader2 className="animate-spin" /> : null}
            {working ? "正在绘制" : "生成预览"}
          </Button>
        </form>

        <section className="flex min-h-80 flex-col gap-4 rounded-2xl border border-border bg-card p-5" aria-live="polite">
          {!ready ? (
            <div className="flex flex-1 flex-col items-start justify-center gap-3 py-10">
              <div className="grid grid-cols-4 gap-1" aria-hidden>
                <span className="size-8 bg-[#18aa18]" />
                <span className="size-8 bg-[#121212]" />
                <span className="size-8 bg-white ring-1 ring-border" />
                <span className="size-8 bg-[#1828dc]" />
              </div>
              <h2 className="font-heading text-2xl">预览会显示在这里</h2>
              <p className="max-w-md text-sm leading-6 text-muted-foreground">
                先用演示种子 sample-secret 和任务号 42 看一张。确认形状之后，再换成比赛种子批量下载。
              </p>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h2 className="font-heading text-2xl">{ready.ids.length === 1 ? "当前这张" : "这一批"}</h2>
                  <p className="text-sm text-muted-foreground">{summary}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button type="button" variant="outline" onClick={() => void downloadOne()} disabled={working}>
                    <Download />
                    下载这一张
                  </Button>
                  <Button type="button" variant="outline" onClick={downloadSheet} disabled={working}>
                    <Download />
                    下载打印页
                  </Button>
                  <Button type="button" onClick={() => void downloadZip()} disabled={working}>
                    <Download />
                    下载压缩包
                  </Button>
                </div>
              </div>
              <div
                className="overflow-auto rounded-xl border border-border p-4"
                style={{
                  backgroundImage:
                    "linear-gradient(45deg, #e7e1d6 25%, transparent 25%), linear-gradient(-45deg, #e7e1d6 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #e7e1d6 75%), linear-gradient(-45deg, transparent 75%, #e7e1d6 75%)",
                  backgroundSize: "18px 18px",
                  backgroundPosition: "0 0, 0 9px, 9px -9px, -9px 0",
                  backgroundColor: "#f7f4ee",
                }}
              >
                {/* Blob URLs are created locally from the canvas; next/image cannot optimize them. */}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={ready.ids.length === 1 ? ready.previewUrl : ready.sheetUrl}
                  alt={ready.ids.length === 1 ? `任务号 ${ready.ids[0]} 的标记` : "这一批标记的打印页"}
                  className="mx-auto h-auto max-h-[32rem] max-w-full"
                />
              </div>
              {ready.ids.length > 1 ? (
                <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                  {ready.ids.map((id, index) => (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setSelected(index)}
                      className={`rounded-lg border px-2 py-2 text-left text-xs ${
                        selected === index ? "border-primary bg-primary/5" : "border-border"
                      }`}
                    >
                      <Thumb modules={ready.modules[index]} />
                      <span className="mt-1 block font-medium">#{id}</span>
                    </button>
                  ))}
                </div>
              ) : null}
              <p className="text-xs leading-5 text-muted-foreground">
                压缩包里的文件名不含任务号，对照表在 manifest.csv。不要把这张表和印了任务号的打印页发出去。
                单张下载的文件名带任务号，方便你自己归档。
              </p>
            </>
          )}
        </section>
      </div>

      <section className="rounded-2xl border border-border bg-card p-5">
        <h2 className="font-heading text-2xl">安装 Python 包</h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
          仓库推到 GitHub 之后，把命令里的地址换成你的仓库。装好的包能生成同样的码，也能从照片里解出任务号。网页画出的图，这个包解得开。
        </p>
        <div className="mt-4 grid gap-3">
          <CommandRow
            label="从 GitHub 安装"
            text={INSTALL_GIT}
            copied={copied === "git"}
            onCopy={() => void copyText(INSTALL_GIT, "git")}
          />
          <CommandRow
            label="已经克隆到本机"
            text={INSTALL_LOCAL}
            copied={copied === "local"}
            onCopy={() => void copyText(INSTALL_LOCAL, "local")}
          />
        </div>
        <p className="mt-4 text-sm leading-6 text-muted-foreground">
          本地预览这个页面：在 web 目录运行 <code className="text-foreground">npm install</code> 和{" "}
          <code className="text-foreground">npm run dev</code>。
        </p>
      </section>
    </div>
  );
}

function CommandRow({
  label,
  text,
  copied,
  onCopy,
}: {
  label: string;
  text: string;
  copied: boolean;
  onCopy: () => void;
}) {
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
      <p className="w-36 shrink-0 text-sm font-medium">{label}</p>
      <code className="min-w-0 flex-1 overflow-x-auto rounded-lg bg-muted px-3 py-2 text-xs sm:text-sm">
        {text}
      </code>
      <Button type="button" variant="outline" onClick={onCopy}>
        {copied ? "已复制" : "复制"}
      </Button>
    </div>
  );
}

function Thumb({ modules }: { modules: string[][] }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let objectUrl = "";
    let cancelled = false;
    void canvasToBlob(drawMarker(modules, 8, 1)).then((blob) => {
      if (cancelled) return;
      objectUrl = URL.createObjectURL(blob);
      setUrl(objectUrl);
    });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [modules]);
  if (!url) return <span className="block h-14 bg-muted" />;
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={url} alt="" className="h-14 w-full object-contain" />
  );
}

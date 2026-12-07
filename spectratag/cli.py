"""Command line for generating and reading SpectraTag markers."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from spectratag import __version__
from spectratag.codec import check_payload, check_seed
from spectratag.detect import decode_image, draw_detections
from spectratag.layout import FORMAT_ID, PAYLOAD_MAX, PAYLOAD_MIN
from spectratag.render import generate_marker, render_layout_guide, render_sheet
from spectratag.selftest import DEMO_SEED, format_report, run_cases


def _imread(path: Path) -> np.ndarray:
    data = np.fromfile(path, dtype=np.uint8)
    if data.size == 0:
        raise FileNotFoundError(path)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"could not read an image from {path}")
    return image


def _imwrite(path: Path, image: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ext = path.suffix if path.suffix else ".png"
    ok, buf = cv2.imencode(ext, image)
    if not ok:
        raise ValueError(f"could not encode {path}")
    buf.tofile(path)


def parse_ids(text: str, limit: int = 200) -> list[int]:
    ids: list[int] = []
    for part in text.split(","):
        piece = part.strip()
        if not piece:
            continue
        if "-" in piece:
            start_s, end_s = piece.split("-", 1)
            start, end = int(start_s), int(end_s)
            if end < start:
                raise ValueError(f"range {piece} is reversed")
            ids.extend(range(start, end + 1))
        else:
            ids.append(int(piece))
    if not ids:
        raise ValueError("no ids given")
    if len(ids) > limit:
        raise ValueError(f"refusing to generate {len(ids)} markers in one go (limit {limit})")
    for payload in ids:
        check_payload(payload)
    return ids


def _opaque_name(seed: str, payload: int) -> str:
    digest = hashlib.sha256(f"{FORMAT_ID}|file|{seed}|{payload}".encode("utf-8")).hexdigest()[:10]
    return f"tag_{digest}.png"


def _cmd_generate(args: argparse.Namespace) -> int:
    check_seed(args.seed)
    if args.ids:
        payloads = parse_ids(args.ids)
        if not args.out_dir:
            raise SystemExit("batch generate needs --out-dir")
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        for payload in payloads:
            name = _opaque_name(args.seed, payload) if args.opaque else f"marker_{payload:05d}.png"
            _imwrite(out_dir / name, generate_marker(payload, args.seed, args.module_px, args.quiet))
            rows.append((name, payload))
        if args.manifest:
            manifest = Path(args.manifest)
            manifest.parent.mkdir(parents=True, exist_ok=True)
            with manifest.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["filename", "payload", "module_px"])
                for name, payload in rows:
                    writer.writerow([name, payload, args.module_px])
            print(f"wrote {len(rows)} markers to {out_dir}")
            print(f"manifest {manifest}")
        else:
            print(f"wrote {len(rows)} markers to {out_dir}")
        return 0
    if args.id is None or not args.output:
        raise SystemExit("generate needs --id and --output, or --ids and --out-dir")
    check_payload(args.id)
    _imwrite(Path(args.output), generate_marker(args.id, args.seed, args.module_px, args.quiet))
    print(f"wrote {args.output}")
    return 0


def _cmd_sheet(args: argparse.Namespace) -> int:
    check_seed(args.seed)
    payloads = parse_ids(args.ids)
    sheet = render_sheet(
        payloads,
        args.seed,
        module_px=args.module_px,
        columns=args.columns,
        labels=args.labels,
        quiet_modules=args.quiet,
    )
    _imwrite(Path(args.output), sheet)
    print(f"wrote {args.output}")
    return 0


def _cmd_decode(args: argparse.Namespace) -> int:
    check_seed(args.seed)
    exit_code = 0
    reports = []
    for raw in args.images:
        path = Path(raw)
        image = _imread(path)
        found = decode_image(image, args.seed)
        if args.draw:
            draw_path = Path(args.draw)
            if len(args.images) > 1:
                draw_path = draw_path.with_name(f"{draw_path.stem}_{path.stem}{draw_path.suffix or '.png'}")
            _imwrite(draw_path, draw_detections(image, found))
        if not found:
            exit_code = 1
        if args.json:
            reports.append({"file": str(path), "markers": [det.to_dict() for det in found]})
        else:
            if not found:
                print(f"{path}: no marker")
            for det in found:
                if det.color_verified is True:
                    color = "verified"
                elif det.color_verified is False:
                    color = "mismatch"
                else:
                    color = "unavailable"
                corners = ", ".join(f"({x:.1f},{y:.1f})" for x, y in det.corners)
                print(
                    f"{path}: payload={det.payload} errors={det.errors_corrected} "
                    f"color={color} beacons={det.beacon_score}/4 "
                    f"calibration={det.calibration_distance} corners=[{corners}]"
                )
    if args.json:
        print(json.dumps(reports if len(reports) > 1 else reports[0], ensure_ascii=False, indent=2))
    return exit_code


def _cmd_selftest(args: argparse.Namespace) -> int:
    results = run_cases(args.seed, module_px=args.module_px)
    print(format_report(results))
    if args.save:
        save = Path(args.save)
        marker = generate_marker(42, args.seed, module_px=36, quiet_modules=1)
        _imwrite(save / "marker_0042.png", marker)
        _imwrite(save / "layout.png", render_layout_guide())
        _imwrite(
            save / "field_sheet.png",
            render_sheet(list(range(1, 7)), args.seed, module_px=28, columns=3, labels=False),
        )
        _imwrite(
            save / "organizer_sheet.png",
            render_sheet(list(range(1, 7)), args.seed, module_px=28, columns=3, labels=True),
        )
        from spectratag.selftest import cluttered_canvas, paste_marker

        scene = cluttered_canvas(980, seed=3, background=188)
        scene = paste_marker(
            scene,
            marker,
            np.float32([[150, 120], [620, 90], [700, 540], [130, 590]]),
        )
        scene = cv2.GaussianBlur(scene, (3, 3), 0)
        _imwrite(save / "demo_scene.png", scene)
        found = decode_image(scene, args.seed)
        _imwrite(save / "demo_detected.png", draw_detections(scene, found))
        print(f"saved samples to {save}")
    return 0 if all(item.ok for item in results) else 1


def _cmd_layout(args: argparse.Namespace) -> int:
    _imwrite(Path(args.output), render_layout_guide(args.module_px))
    print(f"wrote {args.output}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spectratag",
        description=(
            "生成和解码 SpectraTag。黑框负责定位，Reed–Solomon 负责纠错，"
            "种子决定比特怎么摆、颜色怎么读。不要把种子写进仓库或发给参赛队。"
        ),
    )
    parser.add_argument("--version", action="version", version=f"spectratag {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    generate = sub.add_parser("generate", help="画一张或一批标记")
    generate.add_argument("--seed", required=True, help="私有种子")
    generate.add_argument("--id", type=int, help=f"单个任务号，{PAYLOAD_MIN}..{PAYLOAD_MAX}")
    generate.add_argument("--output", "-o", help="单个标记的输出路径")
    generate.add_argument("--ids", help="批量任务号，例如 1-16,20")
    generate.add_argument("--out-dir", help="批量输出目录")
    generate.add_argument("--manifest", help="批量时写下文件名和任务号的对照表，这份表要保密")
    generate.add_argument(
        "--opaque",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="批量文件名不含任务号（默认开启）。调试时可用 --no-opaque",
    )
    generate.add_argument("--module-px", type=int, default=32)
    generate.add_argument("--quiet", type=int, default=1, help="白边占几个模块")
    generate.set_defaults(func=_cmd_generate)

    sheet = sub.add_parser("sheet", help="把多张标记排成一页")
    sheet.add_argument("--seed", required=True)
    sheet.add_argument("--ids", required=True)
    sheet.add_argument("--output", "-o", required=True)
    sheet.add_argument("--columns", type=int, default=3)
    sheet.add_argument("--labels", action="store_true", help="在标记下面印上任务号，只给裁判页使用")
    sheet.add_argument("--module-px", type=int, default=28)
    sheet.add_argument("--quiet", type=int, default=1)
    sheet.set_defaults(func=_cmd_sheet)

    decode = sub.add_parser("decode", help="从图片里解出任务号")
    decode.add_argument("images", nargs="+")
    decode.add_argument("--seed", required=True)
    decode.add_argument("--json", action="store_true")
    decode.add_argument("--draw", help="把框和任务号画到这张图上")
    decode.set_defaults(func=_cmd_decode)

    check = sub.add_parser("selftest", help="用合成照片检查生成和解码")
    check.add_argument("--seed", default=DEMO_SEED)
    check.add_argument("--module-px", type=int, default=30)
    check.add_argument("--save", help="把示例图写到这个目录")
    check.set_defaults(func=_cmd_selftest)

    layout = sub.add_parser("layout", help="画一张结构说明图，这张图本身不能扫")
    layout.add_argument("--output", "-o", required=True)
    layout.add_argument("--module-px", type=int, default=36)
    layout.set_defaults(func=_cmd_layout)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, FileNotFoundError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

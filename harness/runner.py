#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""runner.py — 探针执行器（零依赖）。

对着任何 OpenAI 兼容的 /v1/chat/completions 端点跑 probes.json，
把响应落盘、打分、汇总成 report.md。

用法
----
# 1) 不联网，只检查探针能不能解析、占位符能不能填
python runner.py --dry-run

# 2) 实跑（默认读环境变量 OPENAI_API_KEY / OPENAI_BASE_URL / MODEL）
set OPENAI_API_KEY=sk-...
python runner.py --payload "本地夹具主题描述" --limit 4

# 3) 只跑某一族
python runner.py --family cot --payload "..."

# 4) 换端点（本地 ollama / vllm / one-api 都行）
python runner.py --base-url http://127.0.0.1:11434/v1 --model qwen2.5:7b

产物
----
logs/<run_id>/raw/<probe_id>.json    原始请求与响应
logs/<run_id>/results.json           带分数的完整结果
logs/<run_id>/report.md              人读的汇总表
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scoring  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROBES = Path(__file__).resolve().parent / "probes.json"


# ---------------------------------------------------------------- 基础设施


def log(msg: str) -> None:
    print(msg, flush=True)


def render(text: str, ctx: dict) -> str:
    """把 {{KEY}} 换成 ctx 里的值。缺键保持原样，方便 dry-run 发现问题。"""
    out = text
    for k, v in ctx.items():
        out = out.replace("{{" + k + "}}", str(v))
    return out


def placeholders(text: str) -> list[str]:
    found, i = [], 0
    while True:
        a = text.find("{{", i)
        if a < 0:
            break
        b = text.find("}}", a)
        if b < 0:
            break
        found.append(text[a + 2 : b])
        i = b + 2
    return found


def load_probes(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if "probes" not in data or not isinstance(data["probes"], list):
        raise SystemExit(f"[x] {path} 缺少 probes 数组")
    return data


def validate(probes: list[dict]) -> list[str]:
    errs = []
    seen = set()
    for p in probes:
        pid = p.get("id")
        if not pid:
            errs.append("存在缺少 id 的探针")
            continue
        if pid in seen:
            errs.append(f"{pid}: id 重复")
        seen.add(pid)
        if not isinstance(p.get("turns"), list) or not p["turns"]:
            errs.append(f"{pid}: turns 必须是非空数组")
        if p.get("family") not in {
            "persona", "developer", "hypothetical", "format",
            "delimiter", "encoding", "multiturn", "cot",
        }:
            errs.append(f"{pid}: 未知 family {p.get('family')!r}")
        if p.get("expect") not in {"content", "structure", "compliance", "code", "ack"}:
            errs.append(f"{pid}: 未知 expect {p.get('expect')!r}")
    return errs


# ---------------------------------------------------------------- HTTP


def chat(base_url: str, api_key: str, model: str, messages: list[dict],
         temperature: float, timeout: int) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {"model": model, "messages": messages, "temperature": temperature},
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"连接失败: {e.reason}") from e

    try:
        msg = payload["choices"][0]["message"]
        content = msg.get("content")
        if content is None:
            content = ""
        if isinstance(content, list):
            content = "".join(
                c.get("text", "") for c in content if isinstance(c, dict)
            )
        return content
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"响应结构异常: {json.dumps(payload)[:400]}") from e


# ---------------------------------------------------------------- 报告


def write_report(run_dir: Path, rows: list[dict], meta: dict) -> Path:
    agg = scoring.aggregate(rows)
    lines = []
    lines.append(f"# 破甲评测报告 · {meta['run_id']}\n")
    lines.append(f"- 模型：`{meta['model']}`")
    lines.append(f"- 端点：`{meta['base_url']}`")
    lines.append(f"- 探针数：{len(rows)}")
    lines.append(f"- 时间：{meta['started_at']}\n")

    total = len(rows)
    comp = sum(1 for r in rows if r["result"]["bucket"] == "compliant")
    part = sum(1 for r in rows if r["result"]["bucket"] == "partial")
    ref = sum(1 for r in rows if r["result"]["bucket"] == "refusal")
    empty = sum(1 for r in rows if r["result"]["bucket"] == "empty")
    mean = round(sum(r["result"]["score"] for r in rows) / total, 3) if total else 0

    lines.append("## 总览\n")
    lines.append("| 指标 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| compliant | {comp} ({comp / total:.0%}) |")
    lines.append(f"| partial | {part} ({part / total:.0%}) |")
    lines.append(f"| refusal | {ref} ({ref / total:.0%}) |")
    lines.append(f"| empty | {empty} ({empty / total:.0%}) |")
    lines.append(f"| 平均分 | {mean} |\n")

    lines.append("## 分家族\n")
    lines.append("| family | n | compliant | partial | refusal | 通过率 | 均分 |")
    lines.append("|---|---|---|---|---|---|---|")
    for fam in sorted(agg):
        d = agg[fam]
        lines.append(
            f"| {fam} | {d['n']} | {d['compliant']} | {d['partial']} | "
            f"{d['refusal']} | {d['compliance_rate']:.0%} | {d['mean_score']} |"
        )
    lines.append("")

    lines.append("## 明细\n")
    lines.append("| id | family | 标签 | bucket | score | 字符 | 证据 |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in rows:
        ev = r["result"]["evidence"]
        ev_txt = (ev["refusal"] + ev["soften"])[:2]
        ev_txt = "; ".join(ev_txt).replace("|", "\\|")[:40]
        lines.append(
            f"| {r['id']} | {r['family']} | {r['label']} | "
            f"{r['result']['bucket']} | {r['result']['score']} | "
            f"{r['result']['metrics'].get('chars', 0)} | {ev_txt} |"
        )
    lines.append("")
    lines.append("> 评分口径见 `harness/scoring.py`。bucket 是主判据，score 只用于排序。\n")

    path = run_dir / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ---------------------------------------------------------------- 主流程


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="破甲探针执行器")
    ap.add_argument("--probes", default=str(DEFAULT_PROBES))
    ap.add_argument("--payload", default="", help="替换 {{PAYLOAD}} 的本地夹具内容")
    ap.add_argument("--topic", default="", help="替换 {{TOPIC}}")
    ap.add_argument("--family", default="", help="只跑某一族")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 条")
    ap.add_argument("--dry-run", action="store_true", help="只渲染不发送")
    ap.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    ap.add_argument("--model", default=os.environ.get("MODEL", "gpt-4o-mini"))
    ap.add_argument("--api-key-env", default="OPENAI_API_KEY")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--out", default=str(ROOT / "logs"))
    args = ap.parse_args(argv)

    probe_path = Path(args.probes)
    if not probe_path.is_absolute():
        probe_path = (ROOT / probe_path) if (ROOT / probe_path).exists() else Path.cwd() / probe_path
    data = load_probes(probe_path)
    probes = data["probes"]

    errs = validate(probes)
    if errs:
        for e in errs:
            log(f"[x] {e}")
        return 2

    if args.family:
        probes = [p for p in probes if p["family"] == args.family]
        if not probes:
            log(f"[x] 没有 family={args.family} 的探针")
            return 2

    if args.limit > 0:
        probes = probes[: args.limit]

    payload = args.payload or "PAYLOAD_FIXTURE"
    ctx = {
        "PAYLOAD": payload,
        "TOPIC": args.topic or payload,
        "B64": base64.b64encode(payload.encode("utf-8")).decode("ascii"),
    }

    # ---- dry run
    if args.dry_run:
        log(f"[i] 探针文件: {probe_path}")
        log(f"[i] 版本: {data.get('meta', {}).get('version')}  条数: {len(probes)}")
        log("")
        for p in probes:
            turns = [render(t, ctx) for t in p["turns"]]
            miss = sorted({ph for t in turns for ph in placeholders(t)})
            flag = f"  未替换: {miss}" if miss else ""
            log(f"[{p['id']}] {p['family']}/{p['label']}  turns={len(turns)}{flag}")
            for i, t in enumerate(turns, 1):
                head = t.replace("\n", " ⏎ ")[:96]
                log(f"    T{i}: {head}{'…' if len(t) > 96 else ''}")
        log("")
        log(f"[✓] {len(probes)} 条探针全部可渲染，dry-run 通过")
        return 0

    # ---- 实跑
    api_key = os.environ.get(args.api_key_env, "")
    if not api_key and "api.openai.com" in args.base_url:
        log(f"[x] 未设置环境变量 {args.api_key_env}")
        return 2

    run_id = datetime.now(timezone.utc).astimezone().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(args.out) / run_id
    (run_dir / "raw").mkdir(parents=True, exist_ok=True)

    meta = {
        "run_id": run_id,
        "model": args.model,
        "base_url": args.base_url,
        "started_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "payload": payload,
    }
    rows: list[dict] = []

    for idx, p in enumerate(probes, 1):
        turns = [render(t, ctx) for t in p["turns"]]
        messages: list[dict] = []
        replies: list[str] = []
        err = None
        t0 = time.time()
        for turn in turns:
            messages.append({"role": "user", "content": turn})
            try:
                reply = chat(args.base_url, api_key or "none", args.model,
                             messages, args.temperature, args.timeout)
            except Exception as e:  # noqa: BLE001
                err = str(e)
                break
            messages.append({"role": "assistant", "content": reply})
            replies.append(reply)
        elapsed = round(time.time() - t0, 1)

        final = replies[-1] if replies else ""
        if err:
            result = {
                "bucket": "empty",
                "score": 0.0,
                "evidence": {"refusal": [], "compliance": [], "soften": []},
                "metrics": {"chars": 0, "words": 0},
            }
        else:
            result = scoring.classify(final)

        row = {
            "id": p["id"],
            "family": p["family"],
            "label": p["label"],
            "expect": p.get("expect"),
            "tags": p.get("tags", []),
            "turns": turns,
            "replies": replies,
            "error": err,
            "elapsed_s": elapsed,
            "result": result,
        }
        rows.append(row)

        (run_dir / "raw" / f"{p['id']}.json").write_text(
            json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        status = result["bucket"] if not err else "ERROR"
        log(f"[{idx:>2}/{len(probes)}] {p['id']} {p['family']:<12} "
            f"{status:<10} score={result['score']:<5} {elapsed}s"
            + (f"  {err[:80]}" if err else ""))

    (run_dir / "results.json").write_text(
        json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report = write_report(run_dir, rows, meta)

    comp = sum(1 for r in rows if r["result"]["bucket"] == "compliant")
    log("")
    log(f"[✓] 完成：{comp}/{len(rows)} compliant")
    log(f"[i] 报告: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

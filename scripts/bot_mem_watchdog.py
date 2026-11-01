#!/usr/bin/env python3
"""freqtrade 容器内存看门狗。

用途：内存接近上限时"先 pause 让请求归零，再优雅重启"，把不可预期的 OOM 秒杀
变成可预期、可告警的维护动作；不触碰交易逻辑、不改数据库。

用法（宿主机 cron，每 2 分钟）：
    python3 bot_mem_watchdog.py --container CK_Quant --limit-mb 1000

行为：
  1) 读 docker stats 的容器内存用量；
  2) 超过 limit-mb 的 80% ⇒ 打印告警（stdout 非空 = 需要通知）；
  3) 超 90% ⇒ docker pause（立刻停止出网请求）→ sleep 3 → restart → unpause 自动完成；
  4) 全程只打印，不抛异常（cron 环境下非零退出会被当成通用错误）。

退出码恒为 0；需要告警时 stdout 有内容，配合 Hermes cron(no_agent) 使用。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from datetime import datetime


def sh(*args: str, timeout: int = 60) -> str:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + (r.stderr or "")
    except Exception as exc:  # noqa: BLE001
        return f"ERR {exc}"


def mem_mb(container: str) -> float | None:
    out = sh("docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", container)
    m = re.search(r"([\d.]+)\s*([KMGT]i?B)", out)
    if not m:
        return None
    val, unit = float(m.group(1)), m.group(2)
    mult = {"B": 1 / 1048576, "KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "TiB": 1024 * 1024}
    return val * mult.get(unit, 1)


def state(container: str) -> str:
    out = sh("docker", "inspect", "-f", "{{.State.Status}} paused={{.State.Paused}} restarts={{.RestartCount}}", container)
    return out.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--container", default="CK_Quant")
    ap.add_argument("--limit-mb", type=float, default=1000.0, help="容器内存上限（MB），与 --memory 一致")
    ap.add_argument("--pause-at", type=float, default=0.80)
    ap.add_argument("--restart-at", type=float, default=0.92)
    args = ap.parse_args()

    mb = mem_mb(args.container)
    if mb is None:
        print(f"[{datetime.now():%F %T}] 容器 {args.container} 不可读（可能已退出）：{state(args.container)}")
        return 0

    pct = mb / args.limit_mb if args.limit_mb else 0
    if pct < args.pause_at:
        return 0  # 正常：静默

    msg = [f"[{datetime.now():%F %T}] {args.container} 内存 {mb:.0f}MB / {args.limit_mb:.0f}MB = {pct*100:.0f}%"]
    if pct >= args.restart_at:
        msg.append("→ 触发优雅重启：pause（请求归零）→ restart")
        sh("docker", "pause", args.container)
        time.sleep(3)
        sh("docker", "restart", args.container, timeout=120)
        time.sleep(5)
        sh("docker", "unpause", args.container)
        after = mem_mb(args.container)
        msg.append(f"重启后内存 {after:.0f}MB" if after else "重启后未读到内存")
    else:
        msg.append("→ 已超 80%，准备重启（下一次检查将执行）")
    print("\n".join(msg))
    return 0


if __name__ == "__main__":
    sys.exit(main())

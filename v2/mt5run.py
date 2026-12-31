#!/usr/bin/env python3
"""Compile OrderBlockV2 and run the Strategy Tester without touching the live setup.
- refuses to start if a terminal is already running
- opens an empty chart profile (no EA on a chart) with algo trading off, on a virtual screen
- restores common.ini / terminal.ini afterwards
Usage: mt5run.py compile | test FROM TO [MODEL] [NAME] [key=value ...]"""
import os, re, shutil, subprocess, sys, time, html
from pathlib import Path
P = Path("/mnt/data/.mt5"); M = P / "drive_c/Program Files/MetaTrader 5"; HERE = Path(__file__).resolve().parent
EA = os.environ.get("EA", "OrderBlockV2")
EXP = M / "MQL5/Experts/OrderBlockV2"; ENV = {**os.environ, "WINEPREFIX": str(P), "WINEDEBUG": "-all"}; ENV.pop("WAYLAND_DISPLAY", None)
COMMON = P / "drive_c/users/charles/AppData/Roaming/MetaQuotes/Terminal/Common/Files"


def running():
    """MetaTrader processes of this prefix only: the demo terminal lives in its own prefix and may keep running."""
    out = []
    for p in subprocess.run(["pgrep", "-f", r"[t]erminal64\.exe|[m]etatester64\.exe|[M]etaEditor64\.exe"], capture_output=True, text=True).stdout.split():
        try: env = Path(f"/proc/{p}/environ").read_bytes()
        except OSError: continue
        if b"WINEPREFIX=/mnt/data/.mt5demo\0" not in env: out.append(p)
    return out


def wine(args, timeout):
    """Own virtual screen, kept alive until no MetaTrader process is left (a self-update outlives the first process)."""
    x = subprocess.Popen(["Xvfb", ":97", "-screen", "0", "1280x800x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    try:
        subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=6G", "-p", "CPUWeight=20", "nice", "-n", "15", "wine", *args], env={**ENV, "DISPLAY": ":97"}, timeout=timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0, quiet = time.time(), 0
        idle = 0
        while time.time() - t0 < timeout and quiet < 4:
            time.sleep(1.5); left = running(); quiet = 0 if left else quiet + 1
            # tester agents can outlive the terminal: stop the ones started on our own screen
            cmd = [Path(f"/proc/{p}/cmdline").read_bytes() if Path(f"/proc/{p}").exists() else b"" for p in left]
            idle = idle + 1 if left and all(b"metatester64" in c or not c for c in cmd) else 0
            if idle > 6:
                for p in left:
                    try:
                        if b"DISPLAY=:97\0" in Path(f"/proc/{p}/environ").read_bytes(): os.kill(int(p), 15)
                    except OSError: pass
    finally:
        x.terminate(); x.wait()


def u16(p):
    b = Path(p).read_bytes(); return b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")


def compile_():
    EXP.mkdir(exist_ok=True); shutil.copy(HERE / "ea" / f"{EA}.mq5", EXP); ex = EXP / f"{EA}.ex5"; ex.unlink(missing_ok=True)
    wine([str(M / "MetaEditor64.exe"), "/compile:C:\\OB2MT5\\MQL5\\Experts\\OrderBlockV2\\" + EA + ".mq5", "/log"], 120)
    log = EXP / f"{EA}.log"
    if log.exists(): print("\n".join(l for l in u16(log).splitlines() if re.search(r"error|warning|Result", l)))
    print("ex5:", ex.exists()); return ex.exists()


def test(a, b, model="1", name="ob2", *kv):
    (M / "MQL5/Profiles/Charts/OB2Test").mkdir(exist_ok=True); bak = HERE / "data/config_backup"; bak.mkdir(parents=True, exist_ok=True)
    keep = ["common.ini", "terminal.ini"]
    for f in keep: shutil.copy2(M / "Config" / f, bak / f)
    dep = dict(x.split("=") for x in kv); src = (HERE / "ea" / f"{EA}.mq5").read_text()
    # every input is sent: MT5 otherwise fills the missing ones from the last test, not from the EA defaults
    inp = {k: v.strip('"') for k, v in re.findall(r"^input\s+\w+\s+(Inp\w+)\s*=\s*(\"[^\"]*\"|[^;]+);", src, re.M)}
    inp.update({k: v for k, v in dep.items() if k.startswith("Inp")})
    ini = (f"[Charts]\nProfileLast=OB2Test\n[Experts]\nEnabled=0\nAllowLiveTrading=0\n[Tester]\nExpert=OrderBlockV2\\{EA}\nSymbol=US500\nPeriod=D1\n"
           f"Model={model}\nOptimization=0\nFromDate={a}\nToDate={b}\nDeposit={dep.get('Deposit', '10000')}\nLeverage={dep.get('Leverage', '1:100')}\nCurrency={dep.get('Currency', 'USD')}\n"
           f"ExecutionMode=0\nReport={name}\nReplaceReport=1\nShutdownTerminal=1\n[TesterInputs]\n" + "".join(f"{k}={v}\n" for k, v in inp.items()))
    (P / "drive_c/ob2_test.ini").write_text(ini); rep = M / f"{name}.htm"; rep.unlink(missing_ok=True); (COMMON / "ob2_trades.csv").unlink(missing_ok=True)
    t0 = time.time()
    try:
        wine([str(M / "terminal64.exe"), "/portable", "/profile:OB2Test", r"/config:C:\ob2_test.ini"], 1500)
    finally:
        for f in keep: shutil.copy2(bak / f, M / "Config" / f)
    out = HERE / "results"; out.mkdir(exist_ok=True)
    if (COMMON / "ob2_trades.csv").exists(): shutil.copy(COMMON / "ob2_trades.csv", out / f"{name}.csv")
    print(f"{time.time()-t0:.0f}s report:", rep.exists())
    if rep.exists():
        t = u16(rep); shutil.copy(rep, out / f"{name}.htm")
        for k in ("History Quality", "Bars", "Total Net Profit", "Profit Factor", "Sharpe Ratio", "Balance Drawdown Maximal", "Equity Drawdown Maximal", "Total Trades", "Profit Trades", "Loss Trades"):
            m = re.search(re.escape(k) + r"[^<]*</td>\s*<td[^>]*>\s*(?:<[^>]+>)*([^<]+)", t); print(f"  {k}: {html.unescape(m.group(1)).strip() if m else '?'}")
    else:
        logs = sorted((M / "logs").glob("2*.log"), key=os.path.getmtime)[-1]; print("\n".join(u16(logs).splitlines()[-25:]))


if __name__ == "__main__":
    if running(): sys.exit("A MetaTrader process is already running: not touching it.")
    compile_() if sys.argv[1] == "compile" else test(*sys.argv[2:])

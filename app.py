"""xtshtm 启动器（Python 版，等价于 index.js）。

启动时下载 xtshtm 二进制，然后运行：
    xtshtm -l ws://0.0.0.0:${PORT}/ggjj -token <token> -html

只用标准库，不依赖 Flask。环境变量：
- PORT          监听端口，默认 5000
- XTS_TOKEN     覆盖默认 token
- XTS_BIN_PATH  xtshtm 二进制路径，默认放系统临时目录
                （有些平台 /app 只读，放临时目录不会 EROFS）
- XTSHTM_URL    覆盖下载地址

子进程退出后 3 秒自动重启；5 秒内连退 5 次则放弃退出，
避免平台上无限崩溃循环。SIGINT/SIGTERM 会转发给子进程。
"""

import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

PORT = int(os.environ.get("PORT") or 5000)
XTSHTM_URL = os.environ.get(
    "XTSHTM_URL",
    "https://github.com/fbrav530/one-myweb64/raw/refs/heads/main/app/xtshtm",
)
XTSHTM_PATH = os.environ.get(
    "XTS_BIN_PATH",
    os.path.join(tempfile.gettempdir(), "xtshtm-bin", "xtshtm"),
)
XTSHTM_TOKEN = os.environ.get("XTS_TOKEN") or "sliao530"

RESTART_DELAY = 3        # 退出后等几秒重启
QUICK_FAIL_WINDOW = 5    # 启动后几秒内退出算快速失败
QUICK_FAIL_LIMIT = 5     # 连续快速失败几次就放弃


def log(msg):
    print(msg, flush=True)


def is_elf(path):
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"\x7fELF"
    except OSError:
        return False


def download_xtshtm():
    if is_elf(XTSHTM_PATH):
        log(f"xtshtm 已存在: {XTSHTM_PATH}")
        return
    log(f"正在下载 xtshtm: {XTSHTM_URL}")
    os.makedirs(os.path.dirname(XTSHTM_PATH), exist_ok=True)
    tmp_path = XTSHTM_PATH + ".tmp"
    req = urllib.request.Request(XTSHTM_URL, headers={"User-Agent": "Mozilla/5.0"})
    # urllib 默认跟随重定向，不用像 JS 版那样手动处理 3xx
    with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as f:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
    if not is_elf(tmp_path):
        os.unlink(tmp_path)
        raise RuntimeError("下载到的不是 ELF 二进制，地址可能已失效")
    os.chmod(tmp_path, 0o755)
    os.replace(tmp_path, XTSHTM_PATH)
    log(f"xtshtm 下载完成: {XTSHTM_PATH}")


def self_check():
    """跑一次 --help，提前发现临时目录 noexec 之类的问题。"""
    try:
        subprocess.run(
            [XTSHTM_PATH, "--help"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
    except OSError as e:
        raise RuntimeError(f"xtshtm 无法执行（{XTSHTM_PATH}）: {e}")


def main():
    download_xtshtm()
    os.chmod(XTSHTM_PATH, 0o755)
    self_check()

    args = [XTSHTM_PATH, "-l", f"ws://0.0.0.0:{PORT}/ggjj",
            "-token", XTSHTM_TOKEN, "-html"]
    log(f"启动 xtshtm: {XTSHTM_PATH} -l ws://0.0.0.0:{PORT}/ggjj -token **** -html")

    child = None
    stopping = False

    def forward(sig, _frame):
        nonlocal stopping
        stopping = True
        if child and child.poll() is None:
            child.send_signal(sig)

    signal.signal(signal.SIGINT, forward)
    signal.signal(signal.SIGTERM, forward)

    quick_fails = 0
    while not stopping:
        started = time.time()
        child = subprocess.Popen(args)
        code = child.wait()
        if stopping:
            break
        ran = time.time() - started
        log(f"xtshtm 退出: code={code}，运行了 {ran:.1f} 秒")
        if ran < QUICK_FAIL_WINDOW:
            quick_fails += 1
            if quick_fails >= QUICK_FAIL_LIMIT:
                log(f"{QUICK_FAIL_WINDOW} 秒内连退 {quick_fails} 次，放弃重启")
                return 1
        else:
            quick_fails = 0
        time.sleep(RESTART_DELAY)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"启动失败: {e}", file=sys.stderr, flush=True)
        sys.exit(1)

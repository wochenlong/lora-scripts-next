"""Per-install uv routing for the desktop launcher. Never write global pip settings."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import subprocess
from urllib.parse import urlsplit

PIP = ("https://pypi.org/simple", "https://pypi.tuna.tsinghua.edu.cn/simple",
       "https://mirrors.aliyun.com/pypi/simple")
TORCH = ("https://download.pytorch.org/whl", "https://mirrors.nju.edu.cn/pytorch/whl",
         "https://mirror.sjtu.edu.cn/pytorch-wheels")


def _probe(base, package, env):
    import requests
    # Use exactly the worker's proxy policy (including direct mode).
    url = f"{base}/{package}/"
    with requests.Session() as client:
        client.trust_env = False
        if not requests.utils.should_bypass_proxies(url, no_proxy=env.get("NO_PROXY") or ""):
            proxy = env.get("HTTPS_PROXY") or env.get("https_proxy")
            if proxy:
                client.proxies["https"] = proxy
        with client.get(url, timeout=(2, 3), stream=True) as response:
            if response.status_code != 200 or not response.url.startswith("https://"):
                return False
            body = bytearray()
            for chunk in response.iter_content(16384):
                body.extend(chunk)
                if len(body) >= 65536 or b".whl" in body:
                    break
            body = body.lower()
            return b"href=" in body and (package + "-").encode() in body and b".whl" in body


def _rank(candidates, env):
    import requests
    ranked = {key: [] for key in candidates}
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {pool.submit(_probe, url, key, env): (key, url)
                for key, urls in candidates.items() for url in urls}
        for job in as_completed(jobs):
            key, url = jobs[job]
            try:
                if job.result():
                    ranked[key].append(url)
            except (requests.RequestException, OSError, ValueError):
                continue
    # Always retain the official source, even if its probe timed out.
    for key, urls in candidates.items():
        if urls[0] not in ranked[key]:
            ranked[key].append(urls[0])
    return ranked


def run_install(command, env, run, log, *, auto_pip, auto_torch):
    """Retry only the failed dependency step, never clone, create or clear a venv."""
    if env.get("NEXT_TRAINER_AUTO_SOURCES") != "1" or command[1:3] != ["pip", "install"]:
        return run(command)
    cmd = list(command)
    candidates = {}
    positions = {}
    if "--index-url" not in cmd and auto_pip and not any(
        env.get(key) for key in ("UV_INDEX_URL", "UV_DEFAULT_INDEX", "UV_INDEX", "PIP_INDEX_URL")
    ):
        cmd.extend(["--index-url", PIP[0]])
    for flag in ("--index-url", "--extra-index-url"):
        if flag not in cmd:
            continue
        pos = cmd.index(flag) + 1
        url = cmd[pos].rstrip("/")
        if auto_pip and url == PIP[0]:
            candidates["accelerate"] = PIP
            positions["accelerate"] = pos
        if auto_torch and re.fullmatch(re.escape(TORCH[0]) + r"/cu\d+", url):
            tag = url.rsplit("/", 1)[1]
            candidates["torch"] = [f"{base}/{tag}" for base in TORCH]
            positions["torch"] = pos
    if not candidates:
        return run(command)
    log("[network] 检查可用的依赖索引")
    ranked = _rank(candidates, env)
    # Try the fastest pair, independent channel changes, then the official pair.
    first = {k: v[0] for k, v in ranked.items()}
    routes = [first]
    for key, urls in ranked.items():
        routes.extend({**first, key: url} for url in urls[1:])
    official = {k: v[0] for k, v in candidates.items()}
    if official not in routes:
        routes.append(official)
    for i, route in enumerate(routes):
        attempt = cmd.copy()
        for key, value in route.items():
            attempt[positions[key]] = value
        hosts = ", ".join(urlsplit(v).hostname for v in route.values())
        log(f"[network] {i + 1}/{len(routes)} {hosts}")
        try:
            return run(attempt)
        except subprocess.CalledProcessError as exc:
            if exc.returncode not in (1, 2) or i == len(routes) - 1:
                raise
            log("[network] 当前依赖步骤失败，切换下载源重试")

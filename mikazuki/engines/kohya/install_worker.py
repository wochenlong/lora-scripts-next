"""Task-owned installer supervisor; cancellation kills all uv/audit children."""
import errno
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from mikazuki.engines.install_routes import run_install
from mikazuki.networking import redact
from mikazuki.engines.kohya.environment import install_env, audit_environment, audit_python, process_env
from mikazuki.engines.kohya.extension_state import write_state, fingerprint_facts
from mikazuki.engines.kohya.resource import environment_lock
from mikazuki.engines.kohya.settings import PYTHON_VERSION, Runtime


def interpreter_ok(executable, *, venv):
    if not executable.is_file():
        return False
    # A timeout or access error is not evidence of corruption. Let the
    # supervisor report it instead of clearing an unverified environment.
    probe = (
        "import sys; "
        f"sys.exit(not (sys.version_info[:2] == {tuple(map(int, PYTHON_VERSION.split('.')))} "
        f"and (sys.prefix != sys.base_prefix) == {venv}))"
    )
    try:
        result = subprocess.run([str(executable), "-I", "-c", probe], env=process_env(),
                                capture_output=True, timeout=30)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 193 or exc.errno == errno.ENOEXEC:  # Invalid executable
            return False
        raise
    return result.returncode == 0


def repair_commands(rt, commands):
    """Diagnose under the worker lock, before running any destructive uv step."""
    install_python, create_venv, *dependencies = commands
    if interpreter_ok(rt.python, venv=True):
        from mikazuki.engines.kohya.environment import compute_drift
        audit = audit_environment(rt)
        if "versions" in audit and not compute_drift(audit["versions"]):
            # CUDA/device failures alone cannot be fixed by reinstalling Python.
            return []
        print("[repair] 保留 Python 和虚拟环境，增量检查并补齐依赖", flush=True)
        # uv normally trusts dist-info even if a package's module was deleted.
        # Reinstall only the identified direct dependency, never the whole stack.
        missing = re.search(r"ModuleNotFoundError: No module named '([\w]+)", "\n".join(audit.get("errors", [])))
        if missing:
            module = missing.group(1)
            package = {"open_clip": "open-clip-torch", "lycoris": "lycoris-lora", "cv2": "opencv-python"}.get(module, module)
            for index, command in enumerate(dependencies):
                if any(re.split(r"[=<>!~\[]", arg, 1)[0] == package for arg in command):
                    dependencies[index] = [*command, "--reinstall-package", package]
                    break
        return dependencies

    relative = "python.exe" if os.name == "nt" else "bin/python3"
    candidates = rt.python_install_dir.glob(f"cpython-{PYTHON_VERSION}.*/{relative}")
    if any(interpreter_ok(path, venv=False) for path in candidates):
        print("[repair] 保留独立 Python，仅重建损坏或缺失的虚拟环境", flush=True)
        return [create_venv, *dependencies]
    print("[repair] 未找到可用的独立 Python，恢复解释器后重建虚拟环境", flush=True)
    return [[*install_python, "--reinstall"], create_venv, *dependencies]


def main():
    rt = Runtime(Path(sys.argv[1]))
    plan = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
    facts = {'task_id': sys.argv[3]}
    target = plan.get('target', 'standalone')
    with environment_lock(rt.root):
        try:
            commands = plan['commands']
            if plan['repair'] and target == 'standalone':
                if plan.get('full_reinstall') is True:
                    for path in (rt.root / '.venv', rt.python_install_dir):
                        if path.exists():
                            shutil.rmtree(path)
                else:
                    commands = repair_commands(rt, commands)
            for index, command in enumerate(commands):
                print('[mikazuki-progress] ' + json.dumps({"percent": int(index * 90 / len(commands)), "message": redact(" ".join(command))}, ensure_ascii=False), flush=True)
                print('[install] ' + redact(' '.join(command)), flush=True)
                resolved_cmd = list(command)
                if resolved_cmd and resolved_cmd[0] == 'uv':
                    from mikazuki.engines.portable_venv import find_uv_executable
                    resolved_cmd[0] = find_uv_executable()
                env = install_env(rt)
                run_install(
                    resolved_cmd, env, lambda cmd: subprocess.run(cmd, env=env, check=True),
                    lambda line: print(line, flush=True),
                    auto_pip=plan.get("auto_pip", False), auto_torch=plan.get("auto_torch", False),
                )
            # A main-env upgrade must not write the standalone state file; the
            # GUI-side in-memory marker handles the transition and the next
            # status read re-audits the main env.
            if target == 'main_env':
                audit = audit_python(plan['python'])
                print(json.dumps(audit, ensure_ascii=False), flush=True)
                if not audit['ok']:
                    raise RuntimeError('; '.join(audit['errors']))
                # Record the raised pins so the GUI launcher's requirements
                # check does not roll them back on the next start.
                packages = plan.get('patch_packages')
                if packages:
                    from datetime import datetime, timezone
                    patch_path = rt.project_root / 'config' / 'kohya_env_patch.json'
                    patch_path.parent.mkdir(parents=True, exist_ok=True)
                    patch_path.write_text(json.dumps({
                        'python': plan['python'],
                        'packages': packages,
                        'updated_at': datetime.now(timezone.utc).isoformat(),
                    }, ensure_ascii=False, indent=2), encoding='utf-8')
                    print('[install] wrote env patch: ' + str(patch_path), flush=True)
                print('[mikazuki-progress] ' + json.dumps({'percent': 100, 'message': '环境检查完成'}, ensure_ascii=False), flush=True)
                return
            write_state(rt, 'auditing', facts)
            audit = audit_environment(rt)
            print(json.dumps(audit, ensure_ascii=False), flush=True)
            if not audit['ok']:
                raise RuntimeError('; '.join(audit['errors']))
            write_state(rt, 'ready', {**facts, 'audit': audit, **fingerprint_facts(rt)})
            print('[mikazuki-progress] ' + json.dumps({'percent': 100, 'message': '环境检查完成'}, ensure_ascii=False), flush=True)
        except Exception as exc:
            if target == 'standalone':
                write_state(rt, 'broken', facts, str(exc))
            raise


if __name__ == '__main__':
    main()

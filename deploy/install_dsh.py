#!/usr/bin/env python3
"""Upgrade Node to 24, clean leftovers, install dsh with polling."""
import sys
import time
from pathlib import Path
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

password = Path(r"D:\deploy\ssh_pwd.txt").read_text(encoding="utf-8").strip()
client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect("192.168.5.29", port=22, username="root", password=password, timeout=30)


def exec_cmd(command, timeout=60):
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace").strip()
    err = stderr.read().decode("utf-8", "replace").strip()
    code = stdout.channel.recv_exit_status()
    return out, err, code


def run(command, timeout=300):
    out, err, code = exec_cmd(command, timeout=timeout)
    print(f"$ {command}")
    if out: print(out)
    if err: print("[stderr]", err)
    print(f"[exit {code}]")
    return out, code


def poll(command, label, max_seconds=600):
    exec_cmd(f"rm -f /tmp/{label}.log /tmp/{label}.exit")
    exec_cmd(f"nohup sh -c '{command} > /tmp/{label}.log 2>&1; echo $? > /tmp/{label}.exit' >/dev/null 2>&1 &")
    for i in range(max_seconds // 5):
        time.sleep(5)
        out, _, _ = exec_cmd(f"cat /tmp/{label}.exit 2>/dev/null || echo RUNNING")
        if out.strip() != "RUNNING":
            print(f"{label} exit code:", out.strip())
            break
        if i % 6 == 0:
            print(f"  {label} still running...", (i + 1) * 5, "s")
    else:
        print(f"{label} TIMEOUT")
    log, _, _ = exec_cmd(f"tail -40 /tmp/{label}.log")
    print(f"--- {label} log tail ---\n{log}")


print("== Upgrade Node to 24 ==")
poll("curl -fsSL https://deb.nodesource.com/setup_24.x | bash - && apt-get install -y nodejs", "node24")
run("node -v")

print("== Clean dsh leftovers ==")
run("rm -rf /usr/lib/node_modules/@deepseek-ai/dsh /usr/local/lib/node_modules/@deepseek-ai/dsh")

print("== Install dsh ==")
poll("npm install -g @deepseek-ai/dsh@0.2.2-rc.5", "dsh-install")
out, _err, code = exec_cmd("dsh --version")
print("dsh --version:", out, "(exit", code, ")")
out, _err, code = exec_cmd("dsh web --help")
print("--- dsh web --help ---\n" + out)

client.close()

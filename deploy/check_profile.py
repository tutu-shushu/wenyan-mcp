#!/usr/bin/env python3
import sys
from pathlib import Path
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

password = Path(r"D:\deploy\ssh_pwd.txt").read_text(encoding="utf-8").strip()
client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect("192.168.5.29", port=22, username="root", password=password, timeout=30)

for command in [
    "which pnpm || echo PNPM_MISSING",
    "ls -la /opt/dsh-workspace 2>/dev/null || echo NO_WORKSPACE",
    "ls -la ~/.dsh/profiles/web 2>/dev/null || echo NO_PROFILE_HOME",
    "find /opt/dsh-workspace ~/.dsh -maxdepth 4 -name package.json 2>/dev/null | head -20",
    "cat /opt/dsh-workspace/profiles/web/package.json 2>/dev/null || echo NO_WEB_PKG",
    "cat ~/.dsh/profiles/web/package.json 2>/dev/null || echo NO_HOME_WEB_PKG",
]:
    stdin, stdout, stderr = client.exec_command(command, timeout=30)
    print(f"\n=== $ {command} ===")
    print(stdout.read().decode("utf-8", "replace"))
    err = stderr.read().decode("utf-8", "replace")
    if err.strip(): print("[stderr]", err)

client.close()

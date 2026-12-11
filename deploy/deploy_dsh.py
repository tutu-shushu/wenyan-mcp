#!/usr/bin/env python3
"""Deploy DeepSeek Harness behind nginx (Baota panel) with domain hr.jiayouexp.com."""
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PASSWORD_FILE = Path(r"D:\deploy\ssh_pwd.txt")
DOMAIN = "hr.jiayouexp.com"
WORKDIR = "/opt/dsh-workspace"
UNIT = "/etc/systemd/system/dsh.service"
NGINX_CONF = f"/www/server/panel/vhost/nginx/{DOMAIN}.conf"

password = PASSWORD_FILE.read_text(encoding="utf-8").strip()
client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect("192.168.5.29", port=22, username="root", password=password, timeout=30)


def run(command, check=True):
    stdin, stdout, stderr = client.exec_command(command, timeout=300)
    out = stdout.read().decode("utf-8", "replace").strip()
    err = stderr.read().decode("utf-8", "replace").strip()
    code = stdout.channel.recv_exit_status()
    print(f"$ {command}")
    if out: print(out)
    if err: print("[stderr]", err)
    print(f"[exit {code}]")
    if check and code != 0:
        raise RuntimeError(f"Command failed: {command}")
    return out


def write_file(remote_path, content, mode=0o644):
    run(f"mkdir -p $(dirname {remote_path})")
    sftp = client.open_sftp()
    with sftp.file(remote_path, "w") as handle:
        handle.write(content)
    sftp.chmod(remote_path, mode)
    sftp.close()


print("== 1. Check dsh ==")
version = run("dsh --version", check=False)
if "0.2" not in version:
    raise RuntimeError("dsh not installed")
print("dsh version:", version)

print("== 2. Prepare workspace ==")
run(f"mkdir -p {WORKDIR} && chmod 700 {WORKDIR}")

print("== 3. systemd service ==")
unit_content = f"""[Unit]
Description=DeepSeek Harness Web UI
After=network.target

[Service]
Type=simple
WorkingDirectory={WORKDIR}
Environment=DSH_HOME={WORKDIR}
ExecStart=/usr/bin/dsh --profile web --no-open --host 127.0.0.1 --port 3080 --public-url http://{DOMAIN}/ --trusted-host {DOMAIN}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""
write_file(UNIT, unit_content)
run("systemctl daemon-reload")
run("systemctl restart dsh.service")
run("sleep 3")
run("systemctl --no-pager status dsh.service --no-pager", check=False)

print("== 4. nginx vhost (Baota) ==")
nginx_content = f"""server {{
    listen 80;
    server_name {DOMAIN};

    location / {{
        proxy_pass http://127.0.0.1:3080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_buffering off;
        client_max_body_size 100m;
    }}
}}
"""
write_file(NGINX_CONF, nginx_content)
run("nginx -t")
run("nginx -s reload || systemctl reload nginx", check=False)

print("== 5. Verify ==")
run("curl -s -o /dev/null -w 'LOCAL:%{http_code}\\n' http://127.0.0.1:3080/ || true", check=False)
run(f"curl -s -o /dev/null -w 'DOMAIN:%{{http_code}}\\n' -H 'Host: {DOMAIN}' http://127.0.0.1/ || true", check=False)

print("\n== Deployment done ==")
print("Open http://" + DOMAIN)
print("Start token URL: journalctl -u dsh.service -n 80 --no-pager")
print("Set DeepSeek API Key in Web UI settings.")

client.close()

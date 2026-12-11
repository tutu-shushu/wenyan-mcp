#!/usr/bin/env python3
"""Automated deployment of wenyan-mcp mass HTTP server to the configured server.

The SSH password is read at runtime from PASSWORD_FILE and is never printed
or written into any generated file.
"""

import os
import secrets
import sys
from pathlib import Path

import paramiko

HOST = "192.168.5.29"
PORT = 22
USER = "root"
PASSWORD_FILE = Path(r"D:\deploy\ssh_pwd.txt")

LOCAL_PROJECT = Path(r"d:\AIAgent\wechat_article\wenyan-mcp")
REMOTE_DIR = "/opt/wenyan-mcp"
CONFIG_DIR = "/etc/wenyan"
API_KEY_FILE = f"{CONFIG_DIR}/api-key"
WECHAT_ENV_FILE = f"{CONFIG_DIR}/wechat.env"

EXCLUDE_DIRS = {".git", "node_modules", "dist", ".idea", "tests", ".codebuddy"}
EXCLUDE_FILES = {".env", ".env.test", ".DS_Store", "tsconfig.tsbuildinfo"}


def read_password() -> str:
    if not PASSWORD_FILE.is_file():
        raise SystemExit(f"Password file not found: {PASSWORD_FILE}")
    return PASSWORD_FILE.read_text(encoding="utf-8").strip()


class Remote:
    def __init__(self, client: paramiko.SSHClient):
        self.client = client

    def run(self, command: str, check: bool = True) -> str:
        stdin, stdout, stderr = self.client.exec_command(command, timeout=180)
        out = stdout.read().decode("utf-8", "replace")
        err = stderr.read().decode("utf-8", "replace")
        code = stdout.channel.recv_exit_status()
        if out.strip():
            print(out.strip())
        if err.strip():
            print("[stderr]", err.strip())
        if check and code != 0:
            raise RuntimeError(f"Command failed (exit {code}): {command}")
        return out

    def write_file(self, remote_path: str, content: str, mode: int = 0o644) -> None:
        sftp = self.client.open_sftp()
        parent = os.path.dirname(remote_path)
        if parent:
            self.run(f"mkdir -p {parent}")
        with sftp.file(remote_path, "w") as handle:
            handle.write(content)
        sftp.chmod(remote_path, mode)
        sftp.close()

    def upload_project(self) -> None:
        sftp = self.client.open_sftp()
        self.run(f"mkdir -p {REMOTE_DIR}")
        count = 0
        for root, dirs, files in os.walk(LOCAL_PROJECT):
            rel_root = Path(root).relative_to(LOCAL_PROJECT)
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            if str(rel_root) != "." and any(part in EXCLUDE_DIRS for part in rel_root.parts):
                continue
            remote_root = f"{REMOTE_DIR}/{rel_root.as_posix()}" if str(rel_root) != "." else REMOTE_DIR
            self.run(f"mkdir -p {remote_root}")
            for name in files:
                if name in EXCLUDE_FILES:
                    continue
                local_path = Path(root) / name
                remote_path = f"{remote_root}/{name}"
                sftp.put(str(local_path), remote_path)
                count += 1
        sftp.close()
        print(f"Uploaded {count} project files to {REMOTE_DIR}")


def main() -> None:
    password = read_password()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(HOST, port=PORT, username=USER, password=password, timeout=30)
    remote = Remote(client)

    print("== 1. Environment ==")
    remote.run("cat /etc/os-release | head -5", check=False)
    node_out = remote.run("node -v 2>/dev/null || echo MISSING", check=False).strip()
    print("node:", node_out)

    if "MISSING" in node_out:
        print("Installing Node.js 22 ...")
        remote.run("curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt-get install -y nodejs")
    else:
        try:
            major = int(node_out.lstrip("v").split(".")[0])
        except ValueError:
            major = 0
        if major < 20:
            print("Node.js < 20, upgrading ...")
            remote.run("curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt-get install -y nodejs")

    node_path = remote.run("which node", check=False).strip() or "/usr/bin/node"
    print("node path:", node_path)

    print("== 2. Install global tools ==")
    remote.run("npm install -g pnpm@10.7.1 @wenyan-md/cli")

    print("== 3. Upload project ==")
    remote.upload_project()

    print("== 4. Build project ==")
    remote.run(f"cd {REMOTE_DIR} && rm -f tsconfig.tsbuildinfo && pnpm install --frozen-lockfile && pnpm build")

    print("== 5. Prepare config ==")
    api_key = secrets.token_urlsafe(32)
    remote.run(f"mkdir -p {CONFIG_DIR}")
    remote.write_file(API_KEY_FILE, api_key + "\n", mode=0o600)
    remote.write_file(
        WECHAT_ENV_FILE,
        "WECHAT_APP_ID=REPLACE_WITH_APP_ID\nWECHAT_APP_SECRET=REPLACE_WITH_APP_SECRET\n",
        mode=0o600,
    )
    wenyan_bin = remote.run("which wenyan", check=False).strip() or "/usr/local/bin/wenyan"
    print("wenyan bin:", wenyan_bin)

    official_unit = f"""[Unit]
Description=Wenyan Official Server
After=network.target

[Service]
Type=simple
EnvironmentFile={WECHAT_ENV_FILE}
ExecStart={wenyan_bin} serve --port 3000 --api-key-file {API_KEY_FILE}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""

    mass_unit = f"""[Unit]
Description=Wenyan Mass HTTP Server
After=network.target wenyan-official.service

[Service]
Type=simple
EnvironmentFile={WECHAT_ENV_FILE}
ExecStart={node_path} {REMOTE_DIR}/dist/index.js --serve --port 8080 --api-key-file {API_KEY_FILE} --upstream http://127.0.0.1:3000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""

    remote.write_file("/etc/systemd/system/wenyan-official.service", official_unit)
    remote.write_file("/etc/systemd/system/wenyan-mass.service", mass_unit)

    print("== 6. Start services ==")
    remote.run("systemctl daemon-reload")
    remote.run("systemctl enable --now wenyan-official.service wenyan-mass.service")
    remote.run("sleep 3")
    remote.run("systemctl --no-pager status wenyan-official.service wenyan-mass.service", check=False)

    print("== 7. Firewall ==")
    remote.run("ufw allow 8080/tcp 2>/dev/null || firewall-cmd --permanent --add-port=8080/tcp 2>/dev/null && firewall-cmd --reload 2>/dev/null || true", check=False)

    print("== 8. Verify ==")
    remote.run("curl -s http://127.0.0.1:3000/health || true", check=False)
    remote.run("curl -s http://127.0.0.1:8080/health || true", check=False)
    remote.run(f"curl -s -o /dev/null -w '%{{http_code}}' http://127.0.0.1:8080/verify -H 'x-api-key: {api_key}' || true", check=False)

    client.connect  # keep reference
    client.close()

    print("\n== Deployment finished ==")
    print("IMPORTANT: edit WeChat credentials on the server:")
    print(f"  vi {WECHAT_ENV_FILE}")
    print("  systemctl restart wenyan-official.service wenyan-mass.service")
    print("\nMCP client config:")
    print(
        """{
  "mcpServers": {
    "wenyan-mcp": {
      "command": "wenyan-mcp",
      "args": ["--server", "http://%s:8080", "--api-key", "%s"]
    }
  }
}"""
        % (HOST, api_key)
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("DEPLOY FAILED:", exc, file=sys.stderr)
        raise

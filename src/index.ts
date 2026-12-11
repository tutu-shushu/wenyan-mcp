#!/usr/bin/env node

import fs from "node:fs/promises";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createServer } from "./mcpServer.js";
import { createMassHttpServer } from "./massServer.js";
import { globalStates } from "./utils.js";
import pkg from "../package.json" with { type: "json" };

/**
 * Start the server using stdio transport.
 */
async function mainStdio() {
    const server = createServer();
    const transport = new StdioServerTransport();
    await server.connect(transport);
    console.error("[Init] Wenyan MCP server started successfully and listening for requests...");
}

/**
 * Start the HTTP server that exposes the mass-send endpoints and proxies
 * the official publish endpoints.
 */
async function mainHttp(args: string[]) {
    const argValue = (flag: string) => {
        const index = args.indexOf(flag);
        return index !== -1 && args[index + 1] && !args[index + 1].startsWith("--") ? args[index + 1] : undefined;
    };

    const port = Number(argValue("--port") || 3000);
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
        throw new Error("--port 必须是 1-65535 之间的整数。");
    }

    let apiKey = argValue("--api-key");
    const apiKeyFile = argValue("--api-key-file");
    if (apiKey && apiKeyFile) {
        throw new Error("--api-key 与 --api-key-file 不能同时使用。");
    }
    if (apiKeyFile) {
        apiKey = (await fs.readFile(apiKeyFile, "utf-8")).trim();
        if (!apiKey) {
            throw new Error("--api-key-file 文件内容为空。");
        }
    }

    const upstreamServer = argValue("--upstream");
    const server = createMassHttpServer({
        port,
        apiKey,
        upstreamServer,
        version: pkg.version,
    });

    await new Promise<void>((resolve, reject) => {
        server.once("error", reject);
        server.listen(port, () => {
            console.error(`[Init] Wenyan mass HTTP server listening on port ${port}...`);
            if (upstreamServer) {
                console.error(`[Init] Upstream publish server: ${upstreamServer}`);
            }
            resolve();
        });
    });
}

/**
 * Main entry point: parse command line arguments and start appropriate transport.
 */
async function main() {
    const args = process.argv.slice(2);

    if (args.includes("--serve")) {
        await mainHttp(args);
        return;
    }

    const isClientMode = args.includes("--server");

    if (isClientMode) {
        globalStates.isClientMode = true;
        console.error("[Init] Starting Wenyan MCP server in remote client mode...");

        const serverIndex = args.indexOf("--server");
        if (serverIndex !== -1 && args[serverIndex + 1] && !args[serverIndex + 1].startsWith("--")) {
            globalStates.serverUrl = args[serverIndex + 1];
        }

        const apiKeyIndex = args.indexOf("--api-key");
        if (apiKeyIndex !== -1 && args[apiKeyIndex + 1] && !args[apiKeyIndex + 1].startsWith("--")) {
            globalStates.apiKey = args[apiKeyIndex + 1];
        }
    } else {
        console.error("[Init] Starting Wenyan MCP server in local mode...");
    }

    await mainStdio();
}

// ==========================================
// 全局异常与信号处理 (Graceful Shutdown)
// ==========================================
main().catch((error) => {
    // 必须使用 console.error 输出到 stderr，防止污染 MCP 的 JSON-RPC stdout 通道
    console.error("[Fatal Error] Server initialization failed:", error.message);
    process.exit(1);
});

process.on("unhandledRejection", (reason: any) => {
    console.error("[Unhandled Rejection] An unexpected error occurred:", reason?.message || reason);
    // 注意：在 MCP 中通常不建议直接 exit，记录日志即可，让 Host 决定是否重启
});

process.on("uncaughtException", (error: Error) => {
    console.error("[Uncaught Exception] Critical error:", error.message);
    process.exit(1);
});

// 3. 优雅退出
process.on("SIGINT", () => {
    console.error("[Shutdown] Received SIGINT, exiting...");
    process.exit(0);
});

process.on("SIGTERM", () => {
    console.error("[Shutdown] Received SIGTERM, exiting...");
    process.exit(0);
});

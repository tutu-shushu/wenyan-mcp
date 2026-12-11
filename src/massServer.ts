import http, { type IncomingMessage, type ServerResponse } from "node:http";
import https from "node:https";
import { callMassApi, MASS_ENDPOINTS, type MassEndpoint } from "./massCore.js";

export interface MassServerOptions {
    port: number;
    apiKey?: string;
    upstreamServer?: string;
    version?: string;
}

const MAX_BODY_SIZE = 10 * 1024 * 1024;

function sendJson(res: ServerResponse, status: number, data: unknown) {
    res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
    res.end(JSON.stringify(data));
}

function isAuthorized(req: IncomingMessage, apiKey?: string) {
    if (!apiKey) return true;
    return req.headers["x-api-key"] === apiKey;
}

async function readJsonBody(req: IncomingMessage): Promise<Record<string, any>> {
    const chunks: Buffer[] = [];
    let size = 0;
    for await (const chunk of req) {
        const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
        size += buf.length;
        if (size > MAX_BODY_SIZE) {
            throw new Error("请求体超过 10MB 限制。");
        }
        chunks.push(buf);
    }
    const text = Buffer.concat(chunks).toString("utf-8") || "{}";
    const parsed = JSON.parse(text);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("请求体必须是 JSON 对象。");
    }
    return parsed;
}

/**
 * Proxy non-mass requests (e.g. /upload, /publish) to the official
 * `wenyan serve` HTTP API so clients need only one --server URL.
 */
function proxyToUpstream(req: IncomingMessage, res: ServerResponse, upstreamServer: string) {
    const upstream = new URL(upstreamServer.replace(/\/$/, ""));
    const transport = upstream.protocol === "https:" ? https : http;
    const headers: Record<string, string | string[] | undefined> = { ...req.headers };
    headers.host = upstream.host;

    const proxyReq = transport.request(
        {
            hostname: upstream.hostname,
            port: upstream.port || (upstream.protocol === "https:" ? 443 : 80),
            method: req.method,
            path: req.url,
            headers,
        },
        (proxyRes) => {
            res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
            proxyRes.pipe(res);
        },
    );

    proxyReq.on("error", (error) => {
        if (!res.headersSent) {
            sendJson(res, 502, { code: -1, desc: `上游服务请求失败: ${error.message}` });
        } else {
            res.end();
        }
    });

    req.pipe(proxyReq);
}

export function createMassHttpServer(options: MassServerOptions) {
    return http.createServer(async (req, res) => {
        try {
            const pathname = new URL(req.url || "/", "http://localhost").pathname;

            if (pathname === "/health" && req.method === "GET") {
                sendJson(res, 200, {
                    status: "ok",
                    service: "wenyan-cli",
                    version: options.version || "unknown",
                });
                return;
            }

            if (pathname === "/verify" && req.method === "GET") {
                if (!isAuthorized(req, options.apiKey)) {
                    sendJson(res, 401, { code: -1, desc: "Unauthorized: Invalid API Key" });
                    return;
                }
                sendJson(res, 200, { success: true, message: "Authorized" });
                return;
            }

            if (pathname.startsWith("/mass/")) {
                if (!isAuthorized(req, options.apiKey)) {
                    sendJson(res, 401, { code: -1, desc: "Unauthorized: Invalid API Key" });
                    return;
                }
                const endpoint = pathname.slice("/mass/".length) as MassEndpoint;
                if (!MASS_ENDPOINTS.includes(endpoint)) {
                    sendJson(res, 404, { code: -1, desc: `未知的群发接口: ${endpoint}` });
                    return;
                }
                if (req.method !== "POST") {
                    sendJson(res, 405, { code: -1, desc: "群发接口仅支持 POST 请求。" });
                    return;
                }

                const body = await readJsonBody(req);
                const { app_id, ...payload } = body;
                const finalAppId = typeof app_id === "string" && app_id ? app_id : undefined;
                const data = await callMassApi(endpoint, payload, finalAppId);
                sendJson(res, 200, { success: true, data });
                return;
            }

            if (options.upstreamServer) {
                proxyToUpstream(req, res, options.upstreamServer);
                return;
            }

            sendJson(res, 404, { code: -1, desc: `未找到接口: ${pathname}` });
        } catch (error: any) {
            if (!res.headersSent) {
                sendJson(res, 400, { code: -1, desc: error?.message || String(error) });
            }
        }
    });
}

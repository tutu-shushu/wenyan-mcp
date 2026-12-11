import { getAccessToken, postWechatApi } from "./wechatApi.js";

const MASS_SENDALL_URL = "https://api.weixin.qq.com/cgi-bin/message/mass/sendall";
const MASS_SEND_URL = "https://api.weixin.qq.com/cgi-bin/message/mass/send";
const MASS_PREVIEW_URL = "https://api.weixin.qq.com/cgi-bin/message/mass/preview";
const MASS_GET_URL = "https://api.weixin.qq.com/cgi-bin/message/mass/get";
const MASS_DELETE_URL = "https://api.weixin.qq.com/cgi-bin/message/mass/delete";
const MASS_SPEED_GET_URL = "https://api.weixin.qq.com/cgi-bin/message/mass/speed/get";
const MASS_SPEED_SET_URL = "https://api.weixin.qq.com/cgi-bin/message/mass/speed/set";

export const MASS_ERROR_HINTS: Record<number, string> = {
    48001: "公众号未获得群发接口权限。群发接口仅对已认证的订阅号/服务号（含企业认证）开放。",
    40007: "media_id 非法，请确认素材库中存在该 media_id。",
    43004: "目标用户未关注公众号或拒绝接收消息。",
    45002: "消息内容超过长度限制（文本最长 2048 字节，其它类型素材最长 20000 字节）。",
    45008: "media 大小超过限制。",
};

export type MassEndpoint = "sendall" | "send" | "preview" | "get" | "delete" | "speed/get" | "speed/set";

export const MASS_ENDPOINTS: MassEndpoint[] = [
    "sendall",
    "send",
    "preview",
    "get",
    "delete",
    "speed/get",
    "speed/set",
];

/**
 * Execute a mass-send API call against WeChat directly.
 * Used both by the local MCP mode and by the HTTP server mode.
 */
export async function callMassApi(
    endpoint: MassEndpoint,
    payload: Record<string, unknown>,
    appId?: string,
): Promise<any> {
    const accessToken = await getAccessToken(appId);

    switch (endpoint) {
        case "sendall":
            return await postWechatApi(MASS_SENDALL_URL, accessToken, payload, MASS_ERROR_HINTS);
        case "send":
            return await postWechatApi(MASS_SEND_URL, accessToken, payload, MASS_ERROR_HINTS);
        case "preview":
            return await postWechatApi(MASS_PREVIEW_URL, accessToken, payload, MASS_ERROR_HINTS);
        case "get":
            return await postWechatApi(MASS_GET_URL, accessToken, payload, MASS_ERROR_HINTS);
        case "delete":
            return await postWechatApi(MASS_DELETE_URL, accessToken, payload, MASS_ERROR_HINTS);
        case "speed/get":
            return await postWechatApi(MASS_SPEED_GET_URL, accessToken, payload, MASS_ERROR_HINTS);
        case "speed/set":
            return await postWechatApi(MASS_SPEED_SET_URL, accessToken, payload, MASS_ERROR_HINTS);
        default:
            throw new Error(`未知的群发接口: ${endpoint}`);
    }
}

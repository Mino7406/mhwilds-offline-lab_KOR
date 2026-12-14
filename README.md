# MHWilds Ascendance OBT — 本地服务复现（game preservation）

《Monster Hunter Wilds: Ascendance》公开测试（OBT）结束后，客户端因为拿不到官方服务器响应而无法进入游戏。
这个项目用**本地 TLS 服务桩**复现 OBT 期间的接口行为，让客户端的存档与内容在官方关服后仍可访问。

> 面向存档保存与协议研究。不包含游戏本体、不绕过 DRM、不分发任何 Capcom 资源。

---

## 为什么需要它

OBT 客户端有硬性的在线依赖，关服后表现为三类错误：

| 错误码 | 触发点 | 真实原因 |
|---|---|---|
| `R1118-0-0-FFFFFFFF` | 标题画面 | `GET /systems/<title>/<rev>/system.json` 取不到启动配置 |
| `ES_403` | 主页 / 大厅前 | ①`delivery_data` 里的 CDN banner 签名 URL 过期<br>②`hunter/profile/update` 返回的 **S3 预签名上传地址**过期（`X-Amz-Expires=600`） |
| `EA_19e1a` / `EA_19e615` | 建房间 / 进大厅 | WebSocket 通知通道建不起来，或会话建立失败被遣返 |

关键发现：**OBT 的有效期不存在客户端里，而在服务器下发的 JSON 中**。

```json
// system.json → custom_property (base64)
{ "is_review": false,
  "obt_info": { "env": 1, "start_time": 1796963400, "end_time": 1797310800 },
  "url": { "api":    "https://api.obt.wilds.monsterhunter.com",
           "notify": "wss://notify.obt.wilds.monsterhunter.com",
           "cdn":    "https://cdn.obt.wilds.monsterhunter.com" },
  "web": 6 }
```

把 `end_time` 改成 2050，客户端就永远认为 OBT 仍在进行中。

---

## 架构

```
游戏客户端
   │  hosts 重定向（12 个域名 → 127.0.0.1）
   ▼
本地 TLS 桩 :443  ── HTTPS(自签 CA) ──► HTTP 路由 / WebSocket 桩
   │
   ├─ routes.json    按 host+method+path 回放录制的 msgpack 响应
   ├─ S3 通配        PUT/GET 一律 200（吃掉预签名上传）
   └─ WS 本地桩      101 握手 + 回显 Sec-WebSocket-Protocol: access_token + 回 pong
```

录制与回放分离：`--upstream-live` 时转发到真实服务器并全程录像；默认模式纯本地回放。

---

## 一站式入口：Start.cmd

不想记命令就双击 `_kit\Start.cmd`：

```
============================================================
  MHWilds Ascendance OBT  -  离站台 (Offline Kit)
============================================================

  状态:  桩 运行中 (PID 10620)   |   hosts 已配置   |   CA 已安装

  [1]  一键安装        生成证书、信任 CA、重定向 hosts
  [2]  启动            起桩并启动游戏
  [3]  停止            关闭桩
  [4]  状态检查        桩 / hosts / CA / 进程
  [5]  Steam 伪装      安装或移除模拟层
  [6]  时间与 OBT      忽略时区与期限
  [7]  卸载            移除 hosts / CA
  [8]  打开日志目录
  [0]  退出
```

菜单顶部实时显示三项状态，进了就知道缺什么。

| 选项 | 实际做的事 |
|---|---|
| **1 一键安装** | 检查 Python/msgpack → 生成证书 → 装 CA（用户级，不弹 UAC）→ 写 hosts（弹一次 UAC） |
| **2 启动** | 前置校验 → 起桩（离线回放）→ 自检 4 个域名证书 → 拉起游戏 exe |
| **3 停止** | 关掉 443 上的桩进程 |
| **4 状态** | 桩/hosts/CA/进程/端口/hosts 条目/最近日志一次看全 |
| **5 Steam 伪装** | 交互式安装/卸载 Goldberg 模拟层（原 DLL 自动备份） |
| **6 时间与 OBT** | 体检 OBT 窗口、JWT 过期、响应里的时间窗口、Date 头；加 `-Fix` 一键修复 |
| **7 卸载** | 停桩 → 移除 hosts（UAC）→ 卸 CA → 可选卸 Steam 伪装 |

### 「时间与 OBT」具体做什么

关服后客户端会因为**时间窗口过期**拒绝进入，而且不同时区还会额外偏差几小时。这个选项做四件事：

1. **OBT 窗口**：检查 `system.json → custom_property.obt_info` 的 `start_time`/`end_time`，改成 2023-11 ~ 2050-01
2. **JWT 过期**：把 `rebe_token` 的 `exp` 推到远期（只改 payload，签名段保留）
3. **响应里的窗口字段**：递归扫描所有 msgpack 响应，把 `StartTime`/`EndTime`/`Expire*` 这类**窗口**字段安全化；`elapsed`/`duration`/`timeout` 这类**时长**字段不动
4. **Date 头**：确认桩返回真实 UTC 日期，避免客户端做时间同步校验时失败

窗口全部远期之后，客户端看到的时间要么是 2023 年之前开始、要么是 2050 年才结束，**与本地时区无关**。

---

## 快速开始

### 0. 环境

- Windows 10/11 x64，Python 3.11+
- `pip install msgpack h2`

### 1. 生成并信任证书

```powershell
python _b/certs/make_certs.py
# 装进当前用户根证书存储（不需要管理员）
certutil -addstore -user Root "_b\certs\ca\rootCA.crt"
```

### 2. 重定向域名

```powershell
# 需要管理员
powershell -ExecutionPolicy Bypass -File "_b\tools\install_hosts.ps1"
```

把 12 个 `*.rebe.capcom.com` / `*.playfabapi.com` / `*.obt.wilds.monsterhunter.com` /
`obt-ascendance-hunter-profile.s3.*` 指向 `127.0.0.1`。

> 加速器（迅游 / 部分 Clash 配置）会在启动时重写 hosts。被改掉就用
> `_b\tools\hosts_guard.ps1` 守护，每 3 秒自检恢复。

### 3. 启动桩

```powershell
powershell -ExecutionPolicy Bypass -File "_b\run_server.ps1"
```

或用带进程保护的模式切换：

```powershell
powershell -ExecutionPolicy Bypass -File "_b\tools\switch_mode.ps1" offline
powershell -ExecutionPolicy Bypass -File "_b\tools\switch_mode.ps1" online
powershell -ExecutionPolicy Bypass -File "_b\tools\switch_mode.ps1" status
```

`switch_mode.ps1` 在游戏运行时拒绝切换——切换会掐断连接池，客户端报 `S9052`。

### 4. 自测

```powershell
python _b\selftest.py --port 443
```

期望 4/4 域名 `CN` 匹配、证书链校验通过、msgpack 往返正常。

---

## 目录

```
_b/
├─ certs/make_certs.py      CA + 逐域名证书（增量签发，不重建 CA）
├─ stub/stub_server.py      TLS 443 桩：HTTP 路由 / WebSocket / 录制
├─ stub/ws_frame.py         最小 WS 帧解析（分片 / 掩码 / deflate）
├─ stub/routes.json         脱敏后的回放表
├─ tools/install_hosts.ps1  hosts 重定向（带备份）
├─ tools/hosts_guard.ps1    hosts 守护
├─ tools/install_ca.ps1     根证书安装
├─ tools/switch_mode.ps1    在线 / 离线模式切换（带进程保护）
├─ tools/refresh_tokens.py  刷新 routes 里 JWT 的 exp
├─ selftest.py              证书链 + SNI + msgpack 自测
└─ steam_emu/               Goldberg Steam 模拟层安装/卸载
```

---

## 三个必须知道的实现细节

**① S3 预签名上传要吃掉**
`hunter/profile/update` 返回的是 AWS 预签名 URL（10 分钟有效），客户端拿它 PUT 存档。
把 S3 域名接进桩、PUT 一律回 200，否则客户端卡在这里不发 `/auth/ticket`，后续 WS 全部不会建立。

**② WebSocket 子协议必须回显**
客户端握手带 `Sec-WebSocket-Protocol: access_token, <Ticket>`。
服务器不回 `access_token` 的话，客户端 **62 毫秒就断开**，房间创建报 `EA_19e1a`。

**③ CDN banner 要清空**
`delivery_data/get` 里的 `TitleBannerInfo[].DownloadUrl` 是签名 URL，过期后 403 会被客户端当成致命错误（`ES_403`）。
把 `TitleBannerInfo` 置空即可，UI 只是少个横幅。

---

## 脱离 Steam 启动

官方关服后 Steam 可能不再允许启动该 App。`_b/steam_emu/` 提供可逆的模拟层安装：

```powershell
# 退出游戏和 Steam 后
powershell -ExecutionPolicy Bypass -File "_b\steam_emu\install_emu.ps1"
# 回滚
powershell -ExecutionPolicy Bypass -File "_b\steam_emu\uninstall_emu.ps1"
```

需要先把 [Goldberg](https://github.com/alex47exe/gse_fork) 的 `steam_api64.dll`
（`release/regular/x64/`）放到 `_b/steam_emu/payload/`。项目本身不分发该 DLL。

---

## 回滚

```powershell
powershell -ExecutionPolicy Bypass -File "_b\tools\uninstall_hosts.ps1"
powershell -ExecutionPolicy Bypass -File "_b\tools\uninstall_ca.ps1"
Get-NetTCPConnection -LocalPort 443 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

---

## 已知边界

| 项 | 状态 |
|---|---|
| HTTP 接口 | 已回放，覆盖登录 → 大厅 → 建房间 → 任务 → 结算 |
| WebSocket | 本地桩握手 + 心跳；业务帧只记录不回放（客户端不等响应） |
| 房间协议 | 43 字节自定义二进制，仅在 WS 上做状态上报，未解析语义 |
| 证书 pinning | 未遇到；若客户端校验内置 CA，需要额外 hook |

---

## 致谢

- [REFramework](https://github.com/praydog/REFramework) — 运行时脚本与内存访问
- [Goldberg Steam Emulator](https://github.com/alex47exe/gse_fork) — Steam API 模拟
- 协议结构来自对客户端二进制与 OBT 期间流量的分析

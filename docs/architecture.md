# 架构与数据流

## 分层

| 层 | 组件 | 职责 |
|---|---|---|
| 1 | 浏览器（iPad/手机/PC） | 触摸键盘 UI，把按键变成 HTTP 请求 |
| 2 | `console-kbd`（Python，目标机器） | 认证、协议转换、串口写入、对时、下发主机名与客户端 IP |
| 3 | Pico（CircuitPython） | 解析行协议，生成 USB HID 报文；驱动 OLED |
| 4 | 目标机器内核 | `usbhid` 驱动解析报文，输入子系统投递到当前虚拟终端 |
| 5 | tty / 登录程序 | 接收字符，和真实键盘完全一致 |

## 一次按键

```
手指触摸
   → JS 入队（保证顺序）
   → POST /send {"kind":"text","value":"a"}
   → server.py 转成 "Ta\n" 写入 /dev/serial/by-id/*-if02
   → Pico 查表得到 HID 键码 0x04
   → kb.send_report([0x00,0x00,0x04,0,0,0,0,0])
   → USB 中断传输
   → 内核 usbhid → input → tty 前台进程
```

## 为什么走 CDC 串口而不是网络

RP2040 没有无线；Pico W 虽有 WiFi，但跑 HTTP 服务受内存限制，而且目标机器本来
就有网络。用同一根 USB 线开一个数据串口，省掉无线配置，也省掉一层故障点。

## 设备名为什么会变

Pico 每次重新枚举（重启、重新插拔、固件重载），`ttyACM` 编号可能变化。所以服务
用 `/dev/serial/by-id/*-if02` 这个稳定软链接定位数据口：

- `-if00` 是 console（REPL / 调试输出）
- `-if02` 是 data（协议通道）

`find_device()` 每次打开串口时重新解析，断线后自动重连。

## 时钟与主机名

Pico 没有 RTC，断电就丢时间。服务器每 20 秒下发一次：

```
H<hostname>
S<当天已过秒数>
```

Pico 用 `time.monotonic()` 自己累加，每秒重绘一次，误差在 1 秒内。

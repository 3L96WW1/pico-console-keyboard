# Console Keyboard

![Touch keyboard](docs/screenshot.png)

把一台 **Raspberry Pi Pico** 插在服务器的 USB 口上，让 iPad / 手机 / 任何浏览器
变成这台服务器的**物理键盘**。

不需要显示器、不需要 KVM、不需要在服务器上装驱动 —— 对服务器来说，它就是一把
普通的 USB 键盘。

```
┌────────┐   HTTP + Basic Auth   ┌──────────────────────┐
│ iPad   │ ────────────────────► │ console-kbd (:8090)  │
│ Safari │ ◄──────────────────── │ 运行在目标机器上      │
└────────┘      JSON / 网页       └──────────┬───────────┘
                                             │ USB CDC 串口
                                             │ /dev/ttyACM1
                                 ┌───────────▼───────────┐
                                 │ Pico (CircuitPython)  │
                                 │  ├ USB HID 键盘        │
                                 │  └ I2C → SSD1306 屏    │
                                 └───────────┬───────────┘
                                             │ USB HID 报文
                                 ┌───────────▼───────────┐
                                 │ 目标机器内核 usbhid    │
                                 │ → 当前虚拟终端         │
                                 └───────────────────────┘
```

## 实机

![机柜](docs/rack-setup.jpg)

上面是服务器控制台，下面是 iPad 上跑的网页键盘 —— 整条链路只用了一根 USB 线。

![iPad 键盘](docs/rack-ipad.jpg)

*iPad 上就是这个网页键盘；左边面包板上的就是 Pico 和它的 OLED。*

![Pico 与 OLED](docs/pico-closeup.jpg)

*Pico 插在面包板上，用一根 USB 线接服务器。OLED 显示标题、状态和最近输入的内容。*

![运行状态](docs/pico-oled.jpg)

*机柜里的运行状态：主机名、时间、累计按键数、访问者 IP（已打码）。*

## 为什么做这个

机柜上插键盘很麻烦：要用的时候找不到，不用的时候占地方。而 iPad 就在旁边。

iPad 本身**不能**当蓝牙键盘（iOS 不支持 HID 外设模式），所以中间的 Pico 就是
那个「被服务器当成键盘」的设备 —— 一根 USB 线同时供电和通信。

## 它本质上是什么

`Pico + 这份固件` 本质上是一台**可编程的 USB 键盘** —— 凡是能在键盘上完成的操作，都能写成代码。

顺着这个思路，能扩展的方向很多：

- **自动输入**：开机后自动敲一串命令，或把一段配置一次性打进去
- **自动登录**：用户名和密钥存在服务端，一键注入到登录提示
- **Web 快捷按钮**：点一下直接输入 `sudo reboot`、`tmux attach`，或者启动某个服务
- **多步脚本**：命令 → 等待 → 再输入，组合成「一键部署」
- **状态联动**：OLED 显示负载/温度，按键触发对应操作

这些事用 `expect`、Ansible、SSH 当然也能做，而且更规范、更可维护。Pico 的优势不在「能做」，
而在**它就坐在键盘的位置上**：不依赖网络、不依赖系统里的 agent，连 BIOS 都能敲。

所以 —— 不是因为别的方案做不到，而是因为用 Pico 更好玩。

## 硬件

| 件 | 说明 | 价格 |
|---|---|---|
| Raspberry Pi Pico（RP2040） | 带 WiFi 的 Pico W 也可以，但用不到无线 | ¥30–50 |
| micro-USB 数据线 | **必须是数据线**，纯充电线不行 | — |
| SSD1306 0.91" 128×32 OLED（可选） | I2C，显示主机名/时间/IP | ¥15 |

接线：

```
Pico                OLED
GP8  ─────────────  SDA
GP9  ─────────────  SCL
3V3  ─────────────  VCC
GND  ─────────────  GND
```

Pico 的 USB 口插到**目标机器**上，一根线搞定供电和 HID。

## 安装

### 1. 烧固件

1. 按住 Pico 上的 **BOOTSEL** 插 USB，出现 `RPI-RP2` U 盘
2. 下载 [CircuitPython for Pico](https://circuitpython.org/board/raspberry_pi_pico/)
   的 `.uf2`，拖进 U 盘
3. 板子重启后出现 `CIRCUITPY` 盘

把 `firmware/boot.py`、`firmware/code.py` 复制到 `CIRCUITPY` 根目录。

有 OLED 的话还需要两个库和字体文件（没有 OLED 可跳过）：

```
CIRCUITPY/
├── boot.py
├── code.py
├── font5x8.bin                 ← 从 CircuitPython Bundle 的 examples/framebuf/ 拿
└── lib/
    ├── adafruit_ssd1306.mpy
    └── adafruit_framebuf.mpy
```

库来自 [CircuitPython Bundle](https://circuitpython.org/libraries)，选对应大版本的
`10.x-mpy` 包。

### 2. 装服务器端

在 Pico 插着的那台机器上：

```bash
sudo ./deploy/install.sh
```

脚本会：

- 装 `python3-serial`
- 把服务放到 `/opt/console-kbd`
- 生成随机密码到 `/etc/console-kbd/pass`
- 注册并启动 `console-kbd.service`
- 如果开着 ufw，放行内网网段到 8090

结束后会打印访问地址和密码。

### 3. 打开

```
http://<服务器IP>:8090
用户名 kbd
密码 见 /etc/console-kbd/pass
```

## 网页键盘

- 完整 QWERTY 布局，**不调用系统软键盘**
- Shift 一次性，Caps 常驻大写
- Ctrl 点一下单次生效，**快速点两下锁定**（连按 Ctrl+C 很方便）
- Fn 展开 F1–F12
- Paste 读剪贴板整段发送（适合粘长命令）
- 按键串行排队，快速连打不会乱序
- 按下的键白色高亮，Caps / Ctrl 锁定常亮
- 每次按键会闪一下 Pico 板载 LED
- 顶部实时显示 6 颗风扇转速：**绿色** 低速 / **黄色** 中速 / **红色** 高速（需要 iDRAC + ipmitool）

## OLED 显示（可选）

开机：

```
      - SUCCESS -
   console keyboard
service start
usb hid ready
serial link
host link
_
```

运行：

```
CONSOLE KEYBOARD  USB
my-server
              07:41:22
12 keys
ls -la IP 10.0.10.24
```

主机名、时间、访问 IP 都由服务器端下发，Pico 没有 RTC。

## 通信协议

服务器通过 Pico 的 CDC 数据口发送**一行一条**的命令：

| 命令 | 含义 |
|---|---|
| `T<text>` | 输入文本 |
| `K<key>` | 按一个命名键（`enter`、`esc`、`tab`、`up`、`f5`……） |
| `C<mods>+<key>` | 组合键，如 `Cctrl+c`、`Cctrl+alt+delete` |
| `H<hostname>` | OLED 显示的主机名 |
| `S<seconds>` | 当天已过秒数，用于对时 |
| `I<address>` | OLED 显示的访问者 IP |

协议是文本的，所以你也可以直接用 `screen /dev/ttyACM1 115200` 手动发命令调试。

## 安全

- 网页走 HTTP + Basic Auth，**只在局域网用**
- 防火墙按私有网段放行（10/8、172.16/12、192.168/16）
- 密码随机生成，存在 `/etc/console-kbd/pass`（600）
- 不要在公网暴露 8090：这等价于把键盘交给别人

## 已知限制

- **依赖目标系统运行**：系统挂了或进 BIOS，网页服务也没了。那种场景需要 KVM
  over IP（PiKVM / JetKVM）
- **只作用于当前活动终端**：切到别的 tty，字符会打到那边
- Pico 的 USB 重新枚举后串口名会变（`ttyACM1` → `ttyACM3`），所以服务用
  `/dev/serial/by-id/*-if02` 定位，不写死设备名

## 排错

**串口打不开**

```bash
ls /dev/serial/by-id/           # 应该有两个 -if00(console) 和 -if02(data)
journalctl -u console-kbd -n 30
```

**控制台卡在登录界面**

物理控制台的 agetty 有时候会被一个僵死的 `login` 进程挡住，重启登录服务即可，
不用重启机器：

```bash
sudo systemctl restart kmsconvt@tty1   # 用 kmscon 的情况
sudo systemctl restart getty@tty1      # 用原生 getty 的情况
```

**按键没反应**

- 看 Pico 屏幕是否显示 `USB`（`WAIT` 表示宿主机没打开数据口）
- `journalctl -u console-kbd -n 30` 看有没有串口错误
- 确认浏览器页面右上角是 `connected`

## 项目结构

```
firmware/     CircuitPython 固件（boot.py / code.py）
server/       Python 网页服务 + 前端页面
deploy/       systemd 单元、安装脚本
```

## License

MIT

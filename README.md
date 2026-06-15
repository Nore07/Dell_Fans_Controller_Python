# Dell Fans Controller (Python)

基于 **IPMI over LAN** 的 Dell 服务器风扇控制器（Python + GUI）。通过 iDRAC 读取温度与风扇转速，支持手动调速、多维度恒温、后台监听与历史记录。

> 本程序运行在**你的 Windows 控制端**上，通过 IPMI 远程管理 Dell 服务器风扇，并非在服务器 OS 内安装的服务。

> **项目来源**：本项目参考并部分衍生自 [cw1997/dell_fans_controller](https://github.com/cw1997/dell_fans_controller)（Apache 2.0），在手动 IPMI 控扇思路基础上用 Python 重写并扩展了自动温控、托盘与历史记录等功能。详见 [`ATTRIBUTION.md`](ATTRIBUTION.md)。

<p align="center">
  <img src="docs/screenshots/main-dashboard.png" alt="主界面：温度监控、iDRAC 连接与风扇 RPM" width="900">
</p>

<p align="center"><em>主界面：实时温度、iDRAC 连接、Fan1–Fan6 转速与监听状态</em></p>

---

## 功能特性

| 模块 | 说明 |
|------|------|
| **传感器监控** | CPU / 进风 / 排风温度，Fan1–Fan6 RPM，传感器状态着色 |
| **手动调速** | 滑块 + 快捷档位（静音 / 平衡 / 性能 / 全速），0–100% |
| **恒温调速** | CPU 三段式曲线 + 可选进风 / 排风独立曲线，取最高转速 |
| **多维度温控** | 可同时启用 CPU、进风、排风，各自阈值与目标转速 |
| **控制模式** | 恒温 / 手动 / iDRAC 自动；切换模式需点击「确认应用」才生效 |
| **后台运行** | 关闭窗口最小化到系统托盘，监听不中断 |
| **静默启动** | 勾选后启动即进入托盘后台，不弹出主窗口 |
| **开机自启** | Windows 登录后自动启动（联动静默启动与自动监听） |
| **自动监听** | 程序启动后自动开始监听（可与开机自启联动） |
| **历史记录** | SQLite 记录温度、目标转速、决策说明；matplotlib 趋势曲线 |
| **低转速告警** | 物理风扇 RPM 低于阈值时提示（已排除 Fan Redundancy 等状态项） |

---

## 界面预览

| 恒温调速 | 手动调速 |
|:---:|:---:|
| <img src="docs/screenshots/thermostat-mode.png" alt="恒温调速配置" width="420"> | <img src="docs/screenshots/manual-mode.png" alt="手动调速配置" width="420"> |
| CPU 三段式曲线、多维度温控来源 | 滑块 + 快捷档位，确认后下发 iDRAC |

| 传感器列表 | 历史曲线 |
|:---:|:---:|
| <img src="docs/screenshots/sensors-tab.png" alt="IPMI 传感器列表" width="420"> | <img src="docs/screenshots/history-chart.png" alt="历史温度与目标转速曲线" width="420"> |
| ipmitool 原始传感器读数与阈值 | 24 小时温度 / 目标转速趋势 |

---

## 环境要求

- **操作系统**：Windows 10 / 11（已在 Windows 10 测试）
- **Python**：3.10 及以上（源码运行）；亦可从 [GitHub Releases](https://github.com/Nore07/Dell_Fans_Controller_Python/releases) 下载 Windows 可执行包
- **网络**：控制端能访问 iDRAC IP；服务器已开启 **IPMI over LAN**
- **ipmitool**：`Dell/SysMgt/bmc/ipmitool.exe`（见下方说明）

### ipmitool 放置

将 `ipmitool.exe` 放到项目目录（或 exe 同级目录）：

```text
Dell_Fans_Controller_Python/
└── Dell/
    └── SysMgt/
        └── bmc/
            └── ipmitool.exe
```

程序会在应用根目录及当前工作目录下查找该路径。

---

## 快速开始

### 方式 A：Python 源码运行

#### 1. 克隆仓库

```powershell
git clone https://github.com/Nore07/Dell_Fans_Controller_Python.git
cd Dell_Fans_Controller_Python
```

#### 2. 创建虚拟环境并安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

#### 3. 配置 iDRAC 连接

复制示例配置并填写你的 iDRAC 信息：

```powershell
copy config.ini.example config.ini
```

编辑 `config.ini` 中的 `[ipmi]` 段：

```ini
[ipmi]
ip = 192.168.1.100
user = root
password = your_idrac_password
```

#### 4. 启动程序

```powershell
python main.py
```

开机自启动场景（无控制台窗口）：

```powershell
pythonw main.py --minimized
```

### 方式 B：Windows 可执行包

从 [GitHub Releases](https://github.com/Nore07/Dell_Fans_Controller_Python/releases) 下载最新压缩包（如 `DellFanController-v1.0.1.rar`），解压后：

1. 将 `ipmitool.exe` 放到 `Dell/SysMgt/bmc/`
2. 复制 `config.ini.example` 为 `config.ini` 并填写 iDRAC 信息
3. 双击 `DellFanController.exe` 启动

---

## 使用说明

### 连接与监听

1. 在界面填写 iDRAC IP、用户名、密码，点击 **保存连接**。
2. 选择 **恒温调速** 或 **手动调速**，配置参数后点击 **确认应用恒温模式** / **确认应用手动模式**。
3. 点击 **开始监听**，程序将按 `interval` 间隔轮询传感器并（在恒温模式下）自动调节风扇。

### 控制模式

| 模式 | 行为 |
|------|------|
| **iDRAC 自动** | 点击「恢复自动」，交还 Dell 自带温控 |
| **恒温调速** | 监听期间按温度曲线自动改速；需开启监听才生效 |
| **手动调速** | 确认后下发固定转速；监听期间仅记录数据，不会自动改速 |

切换单选按钮**仅切换编辑面板**，不会立即改变服务器风扇；必须点击对应「确认应用」按钮。

**恒温调速** — CPU 曲线与多维度温控来源：

<p align="center">
  <img src="docs/screenshots/thermostat-mode.png" alt="恒温调速规则配置" width="860">
</p>

**手动调速** — 滑块与快捷档位：

<p align="center">
  <img src="docs/screenshots/manual-mode.png" alt="手动调速设置" width="860">
</p>

### 恒温规则

**CPU 曲线（左栏）**

- `温度 ≥ promax °C` → 恢复 iDRAC 自动（安全兜底）
- `温度 ≥ max °C` → 转速 `maxz %`
- `温度 ≤ min °C` → 转速 `minz %`

**多维度温控（右栏）**

勾选 CPU / 进风 / 排风后，各源独立计算目标转速，**取最高值** 下发。

### 传感器与历史

- **传感器** 页签：展示 ipmitool 返回的完整传感器列表（温度、风扇 RPM、冗余状态等）。
- **历史与日志** 页签：SQLite 持久化的温度与目标转速曲线，以及运行事件日志。

<p align="center">
  <img src="docs/screenshots/sensors-tab.png" alt="传感器列表" width="860">
</p>

<p align="center">
  <img src="docs/screenshots/history-chart.png" alt="历史曲线" width="860">
</p>

### 后台与自启动

| 操作 | 效果 |
|------|------|
| 点击窗口 **×** | 最小化到托盘，监听继续 |
| 托盘 **显示窗口** | 恢复界面 |
| 界面 / 托盘 **退出** | 停止监听并完全退出 |
| **静默启动** | 启动后不显示主窗口，直接进入托盘后台 |
| **开机自启动** | 写入 Windows 当前用户启动项；勾选时会联动静默启动与自动监听 |
| **启动后自动开始监听** | 程序启动约 0.3 秒后自动开始监听 |

再次运行程序时，若已有实例在后台，会唤出已有窗口（单实例）。

---

## 配置说明

完整示例见 [`config.ini.example`](config.ini.example)。

```ini
[thermostat]
promax = 70          # CPU ≥ 此温度恢复 iDRAC 自动
max = 65             # CPU ≥ 此温度 → maxz
min = 55             # CPU ≤ 此温度 → minz
maxz = 30
minz = 15
interval = 10        # 监听间隔（秒）

[thermostat_sources]
cpu = 1
inlet = 0
exhaust = 0

[monitoring]
fan_min_rpm = 360    # 低于此 RPM 触发低转速告警

[logging]
enabled = 1
retention_days = 30

[settings]
mode = thermostat    # 上次生效模式：auto / thermostat / manual
autostart = 0        # 开机自启动
silent_start = 0     # 静默启动（直接进入托盘后台）
auto_monitor = 0     # 启动后自动开始监听
```

历史数据默认保存在 `data/history.db`（首次运行自动创建）。

---

## 项目结构

```text
Dell_Fans_Controller_Python/
├── main.py                      # 程序入口（支持 --minimized）
├── requirements.txt
├── config.ini.example           # 配置模板
├── docs/screenshots/            # README 界面截图
├── Dell/SysMgt/bmc/ipmitool.exe # 需自行放置
└── dell_fan_controller/
    ├── ipmi_client.py           # ipmitool 封装
    ├── fan_control.py           # 设速 / 恢复自动
    ├── thermostat.py            # 单源温控曲线
    ├── multi_thermostat.py      # 多源合并（取最高转速）
    ├── sensor_parser.py         # 传感器解析
    ├── config_manager.py        # config.ini 读写
    ├── history_store.py         # SQLite 历史
    ├── autostart.py             # Windows 开机自启
    ├── single_instance.py       # 单实例 / 唤窗
    ├── paths.py                 # ipmitool 路径查找
    └── gui/
        ├── main_window.py       # 主界面
        ├── history_panel.py     # 历史曲线
        ├── tray_icon.py         # 系统托盘
        └── theme.py             # 界面主题
```

---

## IPMI 命令说明

程序通过 Dell 私有 IPMI 命令控制风扇（与常见开源方案一致）：

```text
关闭自动：raw 0x30 0x30 0x01 0x00
恢复自动：raw 0x30 0x30 0x01 0x01
设置转速：raw 0x30 0x30 0x02 0xff 0xHH   （HH = 0–100 十六进制）
```

---

## 重要说明

1. **持久化范围**  
   - 配置（连接、曲线、自启选项）保存在本机 `config.ini`。  
   - 风扇转速通过 IPMI **即时下发**；**服务器彻底重启后** iDRAC 会恢复自动模式，程序在监听恢复连接时会**自动重新下发**恒温 / 手动转速。  
   - 关闭 GUI 但保持托盘运行时，风扇会停在**最后一次下发的转速**，不再随温度变化。

2. **iDRAC 固件**  
   部分 iDRAC 9 较新固件可能限制手动控扇；若 IPMI 命令失败，可查阅社区方案或考虑固件版本。

3. **Dell 传感器命名**  
   部分机型 CPU 温度在 ipmitool 中显示为 `Temp` 而非 `CPU1 Temp`，程序已做识别；`Fan Redundancy` 等状态项不会参与 RPM 告警。

4. **安全**  
   异常或维护时请点击 **恢复自动**，将风扇交还 iDRAC 管理。

---

## 更新日志

### 2026-06-15

- **静默启动**：新增「静默启动」选项，勾选后程序启动直接进入系统托盘后台，不弹出主窗口；配置项 `silent_start` 写入 `config.ini`。
- **服务器重启后自动恢复监听**：监听线程在 iDRAC 暂时不可达时不再静默退出，改为每 5 秒重试，并在连接恢复后继续轮询温度。
- **服务器重启后重新应用控扇策略**：iDRAC 冷启动会重置为自动调速；程序在传感器读取恢复后会清除转速缓存并**强制重新下发**恒温或手动目标转速。
- **开机自启动联动**：勾选开机自启动时，会同时勾选静默启动与自动监听。

---

## 依赖

- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) — 现代 GUI
- [Pillow](https://python-pillow.org/) — 图像处理
- [matplotlib](https://matplotlib.org/) — 历史曲线
- [pystray](https://github.com/moses-palmer/pystray) — 系统托盘

---

## 参考项目与致谢

| 项目 | 说明 |
|------|------|
| [cw1997/dell_fans_controller](https://github.com/cw1997/dell_fans_controller) | **主要上游参考**：C# + ipmitool 手动调速；Apache 2.0 |

完整归属说明见 [`ATTRIBUTION.md`](ATTRIBUTION.md)，Apache 2.0 合规声明见 [`NOTICE`](NOTICE)。

---

## 许可证与免责声明

- **许可证**：[Apache License 2.0](LICENSE)（与上游 `dell_fans_controller` 一致，便于合规衍生与分发）
- **归属**：[`NOTICE`](NOTICE) · [`ATTRIBUTION.md`](ATTRIBUTION.md)
- **免责**：[`DISCLAIMER.md`](DISCLAIMER.md) — 本软件按「现状」提供，**非 Dell 官方产品**；手动控扇存在过热等风险，生产环境使用前请自行评估

**Dell**、**iDRAC** 为 Dell Technologies Inc. 的商标；本项目与其无官方关联。

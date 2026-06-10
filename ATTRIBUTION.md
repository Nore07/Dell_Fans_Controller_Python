# 项目来源与致谢

## 上游项目

本项目（**Dell Fans Controller Python**）的开发参考并部分衍生自以下开源项目：

| 项目 | 作者 | 仓库 | 许可证 |
|------|------|------|--------|
| **dell_fans_controller** | [cw1997](https://github.com/cw1997) | https://github.com/cw1997/dell_fans_controller | [Apache License 2.0](https://github.com/cw1997/dell_fans_controller/blob/master/LICENSE) |

感谢 **cw1997** 开源 Dell 服务器 IPMI 风扇控制方案，为本项目的 IPMI 命令封装、ipmitool 集成思路与基础交互流程提供了重要参考。

## 衍生关系说明

本仓库为 **Python 语言重写与功能扩展**，并非上游 C# 源码的直接 fork，但以下方面明确参考了上游项目：

1. **IPMI 风扇控制命令**（Dell 私有 raw 命令）
   - 关闭 iDRAC 自动：`raw 0x30 0x30 0x01 0x00`
   - 恢复 iDRAC 自动：`raw 0x30 0x30 0x01 0x01`
   - 设置转速百分比：`raw 0x30 0x30 0x02 0xff 0xHH`
2. **ipmitool 路径约定**：`Dell/SysMgt/bmc/ipmitool.exe`
3. **config.ini 中 IPMI 连接配置**（ip / user / password）
4. **手动调速与恢复自动** 的基本交互流程

## 本项目的独立贡献

在参考上游的基础上，本项目新增或改写了以下内容（版权归本项目贡献者所有，同样以 Apache 2.0 发布）：

- Python + CustomTkinter 图形界面
- 自动恒温调速（CPU / 进风 / 排风多源合并）
- 后台托盘运行、Windows 开机自启、单实例
- SQLite 历史记录与 matplotlib 趋势图
- 低转速告警、传感器解析增强等

## 商标声明

**Dell**、**iDRAC** 及相关标识为 Dell Technologies Inc. 的商标或注册商标。本项目与 Dell Technologies Inc. **无任何官方关联**，亦未获得其授权或背书。

## 许可证合规

- 本项目整体以 **Apache License 2.0** 发布（见根目录 [`LICENSE`](LICENSE)）。
- 上游归属声明见 [`NOTICE`](NOTICE)。
- 分发或二次开发时，请保留 `LICENSE`、`NOTICE` 及本文件中的归属信息。
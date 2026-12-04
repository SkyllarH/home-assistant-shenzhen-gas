# 深圳燃气 · Home Assistant 集成

把深圳燃气微信小程序的账单、待缴金额和日用气记录接入 Home Assistant，在仪表盘查看用气趋势，在能源面板回看历史用量。

[安装与升级](docs/usage.md#安装与升级) · [配置与使用](docs/usage.md) · [版本下载](https://github.com/SkyllarH/home-assistant-shenzhen-gas/releases) · [报告问题](https://github.com/SkyllarH/home-assistant-shenzhen-gas/issues)

[![贡献者](https://img.shields.io/github/contributors/SkyllarH/home-assistant-shenzhen-gas?style=flat-square)](https://github.com/SkyllarH/home-assistant-shenzhen-gas/graphs/contributors)
[![Forks](https://img.shields.io/github/forks/SkyllarH/home-assistant-shenzhen-gas?style=flat-square)](https://github.com/SkyllarH/home-assistant-shenzhen-gas/forks)
[![Stars](https://img.shields.io/github/stars/SkyllarH/home-assistant-shenzhen-gas?style=flat-square)](https://github.com/SkyllarH/home-assistant-shenzhen-gas/stargazers)
[![开放 Issues](https://img.shields.io/github/issues/SkyllarH/home-assistant-shenzhen-gas?style=flat-square)](https://github.com/SkyllarH/home-assistant-shenzhen-gas/issues)
[![MIT 许可证](https://img.shields.io/github/license/SkyllarH/home-assistant-shenzhen-gas?style=flat-square)](LICENSE)
[![维护者 GitHub](https://img.shields.io/badge/GitHub-SkyllarH-181717?style=flat-square&logo=github)](https://github.com/SkyllarH)

## 目录

- [功能与支持范围](#功能与支持范围)
- [快速开始](#快速开始)
- [项目结构](#项目结构)
- [隐私与数据来源](#隐私与数据来源)
- [反馈与贡献](#反馈与贡献)
- [版本与许可](#版本与许可)

## 功能与支持范围

| 在哪里看 | 能看到什么 |
| --- | --- |
| 深圳燃气卡片 | 当前待缴、余额、最近账单、累积用气、按月切换的日用气图及可展开的往期账单 |
| 能源面板 | 从选定日期补录已结束日期的日用气量，之后由后台同步更新 |
| 设备与服务 | 今日和昨日用气、累计表读数、账单属性，以及表具上报的在线状态、电量和阀门状态 |

这是面向深圳燃气微信小程序已绑定户号的独立集成。每个户号可单独添加，并选择一块燃气表用于日用气统计。账单、日记录和表具状态取决于上游返回的数据。集成仅执行只读查询。

## 快速开始

1. 准备 **Home Assistant Core 2026.3.0 或更新版本**，并在深圳燃气微信小程序中绑定自己的户号。
2. 按当前 HA 版本通过 Marketplace、HACS 自定义仓库或 Release 源码 ZIP 安装并重启。[查看安装步骤](docs/usage.md#安装与升级)。
3. 在 **设置 → 设备与服务 → 添加集成** 搜索「深圳燃气」。粘贴小程序请求头，或手动填写同一请求中的 `CodeId` 和 `accountChannelId`。[查看请求头获取方法](docs/usage.md#获取请求头)。
4. 选择户号、燃气表和历史起算日期。起始表读数可选填。
5. 在仪表盘添加「深圳燃气 · Shenzhen Gas」卡片，或在能源面板选择该户号对应的「每日用气量」。[查看卡片和能源设置](docs/usage.md#仪表盘与能源面板)。

[![打开 Home Assistant 并添加深圳燃气](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=shenzhen_gas)

## 项目结构

| 位置 | 职责 |
| --- | --- |
| [`custom_components/shenzhen_gas/`](custom_components/shenzhen_gas/) | Home Assistant 集成、传感器、刷新按钮及中英文界面资源 |
| [`config_flow.py`](custom_components/shenzhen_gas/config_flow.py) | 户号绑定、配置历史起点、会话更新 |
| [`api.py`](custom_components/shenzhen_gas/api.py) 与 [`coordinator.py`](custom_components/shenzhen_gas/coordinator.py) | 深圳燃气只读接口及常规刷新调度 |
| [`history.py`](custom_components/shenzhen_gas/history.py) | 后台同步每日用气并向 Recorder 提交长期统计 |
| [`www/`](custom_components/shenzhen_gas/www/) | 深圳燃气仪表盘卡片 |
| [`docs/`](docs/) 与 [`tools/`](tools/) | 使用指南、卡片 YAML 示例及本地 Surge 归档提取工具 |

## 隐私与数据来源

集成通过 HTTPS 直接连接 `wechat.szgas.com.cn` 查询。会话保存在 Home Assistant 配置条目中，日用气历史保存在 HA 本地，能源统计由 Recorder 管理。Surge 归档提取工具在浏览器本地读取用户选择的文件。

请只查询本人或已获授权的户号，并妥善保管会话、归档和备份。待缴金额、账单和缴费状态以深圳燃气微信小程序为准。

## 反馈与贡献

反馈时请提供 Home Assistant Core 版本、集成版本、复现步骤及脱敏日志。发送前移除会话、令牌、户号、表号、地址和账单个人信息，原始抓包请留在本机。[提交 Issue](https://github.com/SkyllarH/home-assistant-shenzhen-gas/issues)

欢迎通过 Pull Request 改进代码和文档。涉及会话、历史统计或卡片的改动，请在说明中附上验证方法。[查看 Pull Requests](https://github.com/SkyllarH/home-assistant-shenzhen-gas/pulls)

## 版本与许可

安装包和版本说明见 [GitHub Releases](https://github.com/SkyllarH/home-assistant-shenzhen-gas/releases)，历史变更见 [CHANGELOG](CHANGELOG.md)。

原创代码和文档采用 [MIT 许可证](LICENSE)。深圳燃气品牌图、标识及第三方服务适用各自权利和条款，详见[第三方权利声明](NOTICE.md)。

文档结构参考 [Best README Template](https://github.com/shaojintian/Best_README_template)。

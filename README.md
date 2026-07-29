# 群管理器（Group Manager）

<p align="center">
  <img src="assets/logo.svg" alt="群管理器 Logo" width="128" height="128" />
</p>

<p align="center">
  <strong>功能强大的 AstrBot 群组管理插件</strong>
</p>

<p align="center">
  <a href="https://github.com/" target="_blank">
    <img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License" />
  </a>
  <a href="https://github.com/" target="_blank">
    <img src="https://img.shields.io/badge/version-1.2.0-blue.svg" alt="Version" />
  </a>
  <a href="https://github.com/" target="_blank">
    <img src="https://img.shields.io/badge/AstrBot-≥4.0.0-orange.svg" alt="AstrBot Version" />
  </a>
</p>

---

## 目录

- [项目简介](#项目简介)
- [核心功能](#核心功能)
- [功能截图](#功能截图)
- [环境要求](#环境要求)
- [安装步骤](#安装步骤)
- [配置方法](#配置方法)
- [使用方法](#使用方法)
- [命令一览](#命令一览)
- [配置说明](#配置说明)
- [目录结构](#目录结构)
- [开源协议](#开源协议)
- [联系方式](#联系方式)

---

## 项目简介

**群管理器（Group Manager）** 是一个功能强大的 AstrBot 群组管理插件，专为需要高效管理社群的群主和管理员设计。插件提供了从日常互动到安全管理的全方位功能，包括打卡系统、睡眠作息记录、敏感词过滤、举报处理、入群验证、数据统计以及功能丰富的 WebUI 管理后台。

插件基于 AstrBot 框架开发，支持多平台接入（aiocqhttp、qq_official、telegram、discord、lark），采用模块化架构，各功能独立运作、互不干扰。

### 设计理念

- **模块化**：每个功能模块独立，可按需开启/关闭
- **轻量高效**：数据写入采用节流机制，减少 IO 开销
- **安全可靠**：敏感词过滤、举报禁言、入群验证多层次防护
- **用户友好**：丰富的命令触发词、图片化的数据展示、直观的 Web 管理界面

---

## 核心功能

### 1. 打卡系统
- 每日打卡，记录连续打卡天数和累计次数
- 打卡奖励金币机制，连续打卡额外奖励
- 自动生成打卡排行榜图片
- 支持自定义打卡成功/重复提示语

### 2. 睡眠作息记录
- 自动识别群成员的「早安」「晚安」消息
- 记录入睡时间、起床时间、睡眠时长
- 统计连续打卡天数，生成作息报告
- 支持自定义触发词正则匹配
- 提供重复晚安、孤立早安等边界场景处理策略

### 3. 敏感词过滤
- 全局敏感词列表，自动检测群消息
- 自动撤回违规消息，发送警告通知
- 阶梯式禁言处罚（首次/二次/三次违规逐级加重）
- 支持白名单/黑名单用户豁免
- 管理员通知与日志记录

### 4. 举报与禁言
- 快速举报：`举报 @用户 理由` / `举报 QQ号 理由` / 回复消息 + `举报 理由`
- 多步会话举报流程：引导用户完成举报操作
- 管理员 WebUI 处理举报：通过/驳回/删除
- 自动禁言：举报通过后自动对被举报人执行禁言
- 多渠道通知：支持私信、群聊或两者兼有的方式通知举报人、被举报人和管理员

### 5. 入群验证
- 动态数学题验证（防机器人效果好）
- 自定义问答验证模式
- 超时倒计时、答错次数限制
- 验证失败自动踢出或禁言
- 支持群内和私信双渠道发送验证消息

### 6. 数据统计
- 实时统计群成员活跃度、消息数量
- 数据保留策略，自动清理过期数据
- 生成个人信息卡片图片，包含打卡、金币、举报、作息等数据
- 活跃成员排行榜

### 7. WebUI 管理后台
- 数据概览仪表盘：统计卡片、趋势图表
- 打卡排行管理
- 活跃成员查看
- 举报记录管理（处理/驳回/删除）
- 个人数据查看与编辑
- 全局配置管理（所有配置项可视化编辑）
- 深色模式支持
- 支持独立端口运行（无需通过 AstrBot 面板）

---

## 功能截图

> 截图位于 [`assets/screenshots/`](assets/screenshots/) 目录，可点击查看大图。

### WebUI 数据看板总览

![数据看板总览](assets/screenshots/dashboard-overview.jpg)

### 数据统计与趋势

![数据统计](assets/screenshots/data-statistics.jpg)

### 每日打卡排行

![打卡排行](assets/screenshots/checkin-ranking.jpg)

---

## 环境要求

| 依赖 | 最低版本 | 说明 |
|------|----------|------|
| Python | 3.8+ | 推荐使用 3.10+ |
| AstrBot | ≥ 4.0.0 | 插件基于 AstrBot 框架 |
| 操作系统 | Windows / Linux / macOS | 支持主流操作系统 |

### 平台支持

| 平台 | 支持状态 |
|------|----------|
| aiocqhttp (QQ) | ✅ 完全支持 |
| qq_official (QQ 官方) | ✅ 完全支持 |
| Telegram | ✅ 完全支持 |
| Discord | ✅ 完全支持 |
| Lark (飞书) | ✅ 完全支持 |

### 额外依赖

```
hypercorn>=0.16.0
quart>=0.19.0
```

---

## 安装步骤

### 方式一：AstrBot 插件市场安装

1. 打开 AstrBot 控制台
2. 进入「插件市场」或「扩展管理」
3. 找到「群管理专属插件」并点击安装
4. 重启 AstrBot 即可

### 方式二：手动安装

1. 下载最新版本的插件包 `astrbot_plugin_group_manager.zip`
2. 解压到 AstrBot 的 `plugins` 目录下
3. 目录结构应为：
   ```
   AstrBot根目录/
   └── plugins/
       └── astrbot_plugin_group_manager/
           ├── main.py
           ├── metadata.yaml
           ├── _conf_schema.json
           ├── modules/
           ├── assets/
           └── pages/
   ```
4. 重启 AstrBot 服务

### 方式三：从源码安装

```bash
# 克隆仓库
git clone <repository_url>.git

# 进入项目目录
cd astrbot_plugin_group_manager

# 安装依赖
pip install -r requirements.txt

# 将插件目录复制到 AstrBot 的 plugins 下
cp -r . <AstrBot插件目录>/astrbot_plugin_group_manager/

# 重启 AstrBot
```

---

## 配置方法

### 配置入口

插件的所有配置可通过以下两种方式修改：

1. **AstrBot WebUI**：进入 AstrBot 控制台 → 插件管理 → 群管理插件 → 配置
2. **独立 WebUI**：配置 `webui_config.webui_enabled` 为 `true` 后，通过独立端口访问

### 基础配置示例

在 AstrBot 插件配置中，常见的配置项包括：

```yaml
# 菜单配置
menu_config:
  menu_trigger: "菜单"          # 菜单触发词
  menu_title: "群管理专属菜单"   # 菜单标题

# 打卡配置
checkin_config:
  checkin_enabled: true
  checkin_coins_reward: 10      # 每次打卡金币
  checkin_streak_bonus: 5       # 连续打卡额外金币

# 举报配置
report_config:
  report_enabled: true
  report_cooldown_seconds: 60   # 举报冷却时间
  default_mute_minutes: 30      # 默认禁言时长

# 入群欢迎配置
welcome_config:
  welcome_enabled: true
  verify_enabled: false         # 入群验证开关
```

---

## 使用方法

### 触发菜单

在群内发送菜单触发词（默认 `菜单`）即可调出功能菜单：

```
用户：菜单
机器人：
╔══════════════════════════════╗
║     群管理专属菜单              ║
╠══════════════════════════════╣
║ 基础功能                      ║
║  每日打卡    数据统计          ║
║  个人信息    功能介绍          ║
║                               ║
║ 互动功能                      ║
║  举报投诉    睡眠作息          ║
║  敏感词管理                    ║
║                               ║
║ 管理功能（管理员专属）          ║
║  管理员列表  入群欢迎           ║
╚══════════════════════════════╝
请回复对应关键词查看详情
```

### 打卡

```
每日打卡 / 打卡 / 签到        → 执行打卡
打卡排行 / 签到排行 / 打卡排名  → 查看排行榜
```

### 睡眠作息

```
早安 / 早上好                 → 记录起床时间
晚安 / 睡了 / 睡觉了           → 记录入睡时间
作息 / 睡眠                   → 查看作息菜单
作息统计 / 睡眠统计            → 查看个人作息数据
```

### 举报

```
举报 @用户 理由               → 快速举报（艾特方式）
举报 QQ号 理由                → 快速举报（QQ号方式）
（回复某条消息后）举报 理由     → 快速举报（回复方式）
举报 / 投诉                   → 进入多步举报菜单
举报列表 / 举报记录            → 查看举报列表（管理员）
```

### 敏感词管理（管理员）

```
敏感词                        → 进入敏感词管理菜单
敏感词 添加 词1,词2           → 添加敏感词
敏感词 删除 词1                → 删除敏感词
敏感词 列表                   → 查看敏感词列表
敏感词 清空                   → 清空所有敏感词
```

### 管理功能（管理员专属）

```
管理功能 / 管理                → 管理菜单
添加管理员 @用户               → 添加群管理员
删除管理员 @用户               → 删除群管理员
管理员列表 / 管理员            → 查看管理员列表
```

### 个人信息

```
个人信息 / 信息                → 查看个人信息卡片
修改昵称 新昵称                → 修改群内昵称
```

### 数据统计

```
数据统计 / 统计                → 查看群统计信息
```

### 入群欢迎（管理员）

```
入群欢迎 / 欢迎                → 查看入群欢迎配置
```

---

## 命令一览

### 基础功能

| 命令 | 说明 | 权限 |
|------|------|------|
| `菜单` / 触发词 | 调出功能菜单 | 所有人 |
| `基础功能` | 查看基础功能分类 | 所有人 |
| `互动功能` | 查看互动功能分类 | 所有人 |
| `睡眠作息` / `作息菜单` | 查看睡眠功能分类 | 所有人 |
| `管理功能` / `管理` | 查看管理功能分类 | 管理员 |
| `每日打卡` / `打卡` / `签到` | 执行每日打卡 | 所有人 |
| `打卡排行` / `签到排行` | 查看打卡排行榜 | 所有人 |
| `数据统计` / `统计` | 查看群统计信息 | 所有人 |
| `个人信息` / `信息` | 查看个人信息卡片 | 所有人 |
| `修改昵称 XXX` / `改名 XXX` | 修改群内昵称 | 所有人 |
| `功能介绍` / `介绍` | 查看插件功能介绍 | 所有人 |

### 睡眠作息

| 命令 | 说明 | 权限 |
|------|------|------|
| `早安` / `早上好` | 记录起床时间 | 所有人 |
| `晚安` / `睡了` / `睡觉了` | 记录入睡时间 | 所有人 |
| `作息` / `睡眠` | 查看作息菜单 | 所有人 |

### 举报与敏感词

| 命令 | 说明 | 权限 |
|------|------|------|
| `举报 @用户 理由` | 快速举报（艾特方式） | 所有人 |
| `举报 QQ号 理由` | 快速举报（QQ号方式） | 所有人 |
| 回复消息 + `举报 理由` | 快速举报（回复方式） | 所有人 |
| `举报` / `投诉` | 进入多步举报菜单 | 所有人 |
| `举报列表` / `举报记录` | 查看举报列表 | 管理员 |
| `敏感词` | 进入敏感词管理 | 管理员 |

### 管理员命令

| 命令 | 说明 | 权限 |
|------|------|------|
| `添加管理员 @用户` | 添加群管理员 | 管理员 |
| `删除管理员 @用户` | 删除群管理员 | 管理员 |
| `管理员列表` / `管理员` | 查看管理员列表 | 管理员 |
| `入群欢迎` / `欢迎` | 管理入群欢迎配置 | 管理员 |

---

## 配置说明

### 配置分组总览

| 配置分组 | 说明 | 主要配置项 |
|----------|------|------------|
| `access_config` | 访问权限 | 群白名单、群黑名单、管理员白名单、严格白名单模式 |
| `menu_config` | 菜单配置 | 触发词、标题、底部提示、提示语 |
| `menu_modules` | 模块开关 | 各功能模块的启用/关闭 |
| `checkin_config` | 打卡配置 | 开关、提示语、排行榜人数、金币奖励 |
| `report_config` | 举报配置 | 开关、冷却时间、每日上限、禁言配置 |
| `welcome_config` | 入群欢迎 | 欢迎消息、验证配置、超时处理 |
| `stat_config` | 统计配置 | 开关、日活时段、数据保留天数 |
| `sleep_config` | 睡眠作息 | 触发词、回复模板、边界策略 |
| `sensitive_config` | 敏感词 | 词库、处罚阶梯、白名单黑名单 |
| `webui_config` | WebUI 配置 | 独立WebUI开关、端口、令牌 |
| `email_config` | 邮箱通知 | SMTP配置、管理员邮箱 |

### 常用配置项详解

#### access_config — 访问权限

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `group_whitelist` | list | `[]` | 只在此名单中的群生效（空=不限） |
| `group_blacklist` | list | `[]` | 此名单中的群完全不响应任何功能 |
| `admin_whitelist` | list | `[]` | 可使用管理功能的用户ID列表 |
| `strict_whitelist` | bool | `false` | 开启后仅白名单群可用 |

#### checkin_config — 打卡配置

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `checkin_enabled` | bool | `true` | 启用打卡功能 |
| `checkin_success_msg` | string | 见下方 | 打卡成功提示，支持变量 `{username}` `{days}` `{total}` |
| `checkin_repeat_msg` | string | 见下方 | 重复打卡提示 |
| `checkin_rank_limit` | int | `10` | 排行榜显示人数 |
| `checkin_coins_reward` | int | `10` | 每次打卡获得金币数 |
| `checkin_streak_bonus` | int | `5` | 连续打卡额外金币 |

#### report_config — 举报配置

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `report_enabled` | bool | `true` | 启用举报功能 |
| `report_cooldown_seconds` | int | `60` | 同一用户两次举报最小间隔（秒） |
| `max_reports_per_day` | int | `5` | 每用户每日举报上限（0=不限） |
| `default_mute_minutes` | int | `30` | 举报通过后默认禁言（分钟） |
| `default_warn` | bool | `true` | 是否默认警告被举报人 |
| `mute_notify_method` | string | `both` | 禁言通知方式：private/group/both |
| `warn_method` | string | `private` | 警告发送方式：private/group/both |
| `notify_reporter_on_handle` | bool | `true` | 处理后是否通知举报人 |
| `notify_admins_on_report` | bool | `true` | 收到举报是否通知管理员 |

#### welcome_config — 入群欢迎

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `welcome_enabled` | bool | `true` | 入群欢迎总开关 |
| `welcome_message` | text | 见下方 | 欢迎消息模板，支持变量 |
| `welcome_group` | bool | `true` | 是否在群内发送欢迎 |
| `welcome_private` | bool | `false` | 是否私信发送欢迎 |
| `verify_enabled` | bool | `false` | 入群验证总开关 |
| `verify_mode` | string | `math` | 验证模式：math(动态数学题)/custom(自定义) |
| `verify_timeout` | int | `300` | 验证超时时间（秒） |
| `verify_max_retries` | int | `3` | 最大答错次数 |
| `verify_fail_action` | string | `kick` | 验证失败动作：kick/mute/warn |

#### sleep_config — 睡眠作息

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `enabled` | bool | `true` | 启用睡眠作息功能 |
| `good_morning_patterns` | list | 见默认 | 早安触发词正则 |
| `good_night_patterns` | list | 见默认 | 晚安触发词正则 |
| `reply_mode` | string | `static` | 回复模式：static(模板)/llm(大模型) |
| `duplicate_night_policy` | string | `ignore` | 重复晚安处理：ignore/update_open/create_new |
| `orphan_morning_policy` | string | `warn_only` | 孤立早安处理：warn_only/create_closed_session |
| `day_boundary_hour` | int | `5` | 统计日界线小时 |

#### sensitive_config — 敏感词

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `enabled` | bool | `false` | 启用敏感词检测 |
| `word_list` | list | `[]` | 全局敏感词列表 |
| `enable_recall` | bool | `true` | 检测到后自动撤回消息 |
| `enable_warn` | bool | `true` | 检测到后发送警告私信 |
| `enable_mute` | bool | `false` | 检测到后阶梯禁言 |
| `mute_seconds_1st` | int | `60` | 首次违规禁言（秒） |
| `mute_seconds_2nd` | int | `300` | 二次违规禁言（秒） |
| `mute_seconds_3rd` | int | `3600` | 三次+违规禁言（秒） |

#### webui_config — 独立 WebUI

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `webui_enabled` | bool | `false` | 启用独立 WebUI |
| `webui_host` | string | `0.0.0.0` | WebUI 监听地址 |
| `webui_port` | int | `5678` | WebUI 端口 |
| `webui_token` | string | `""` | 访问令牌（空=无需登录） |

---

## 目录结构

```
astrbot_plugin_group_manager/
├── main.py                  # 插件主入口，GroupManagerPlugin 类
├── metadata.yaml            # 插件元数据（名称、版本、描述）
├── _conf_schema.json        # 配置项 schema 定义
├── requirements.txt         # 依赖声明
├── standalone_webui.py      # 独立 WebUI 服务器
├── modules/                 # 功能模块
│   ├── __init__.py
│   ├── base.py              # 基类：权限、持久化、消息发送
│   ├── checkin.py           # 打卡模块
│   ├── data_manage.py       # 数据管理模块
│   ├── menu.py              # 菜单模块
│   ├── private.py           # 私信模块
│   ├── report.py            # 举报模块
│   ├── sensitive.py         # 敏感词模块
│   ├── sleep.py             # 睡眠作息模块
│   ├── stat.py              # 数据统计模块
│   ├── utils.py             # 工具函数
│   ├── web_api.py           # Web API 模块
│   └── welcome.py           # 入群欢迎/验证模块
├── assets/                  # 静态资源
│   ├── logo.svg             # 插件 Logo
│   ├── checkin.html         # 打卡结果图片模板
│   ├── profile.html         # 个人信息图片模板
│   └── rank.html            # 打卡排行榜图片模板
├── pages/                   # WebUI 页面
│   └── dashboard/
│       ├── index.html       # 数据看板页面结构
│       ├── style.css        # 页面样式（亮色+深色）
│       ├── app.js           # 页面逻辑
│       └── login.html       # 独立 WebUI 登录页
└── data/                    # 运行时数据（自动生成）
    └── astrbot_plugin_group_manager/
        ├── stats.json       # 统计数据
        ├── admins.json      # 管理员数据
        ├── checkins.json    # 打卡数据
        ├── reports.json     # 举报数据
        └── sleep.json       # 睡眠数据
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。

```
MIT License

Copyright (c) 2026 YOYOFeelings

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 联系方式

### 作者联系方式

- **QQ**: 3197614520

### 交流群

- **群管理器交流群**: 200317338

### 机器人交流专用群

- **机器人交流群**: 932593560

---

## 贡献

本项目已开源至 [GitHub](https://github.com/YOYOFeelings/astrbot-plugin-group-manager)，欢迎提交 Issue、Pull Request 贡献代码，也欢迎提出功能建议和 Bug 反馈。

### 贡献流程

1. Fork 本仓库
2. 创建功能分支 (`git checkout -b feature/amazing-feature`)
3. 提交更改 (`git commit -m 'Add some amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 提交 Pull Request

### 代码规范

- Python 代码遵循 PEP 8 规范
- 所有代码注释使用中文
- 新增功能请同步更新文档和配置 schema
- 修改功能前请先阅读 `BUG_RECORDS.md` 和 `USER_PREFERENCES.md`

---

<p align="center">
  <strong>感谢使用群管理器！</strong>
</p>
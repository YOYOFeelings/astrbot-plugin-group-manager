# 项目结构说明

## 项目概述

**群管理专属插件**（astrbot_plugin_group_manager）是基于 AstrBot 框架开发的群管理插件，提供群菜单、数据统计、打卡、举报、成员管理等功能。

- **插件名称**: astrbot_plugin_group_manager
- **显示名称**: 群管理专属插件
- **版本**: 1.1.0
- **支持平台**: aiocqhttp、qq_official、telegram、discord、lark
- **AstrBot 版本要求**: >=4.0.0

---

## 目录结构

```
astrbot_plugin_group_manager/
├── main.py                  # 插件主入口，核心逻辑
├── metadata.yaml            # 插件元数据（名称、版本、描述等）
├── _conf_schema.json        # 配置项 schema 定义
├── requirements.txt         # 依赖声明（本插件无额外依赖）
├── assets/                  # 静态资源（HTML 模板，用于生成图片）
│   ├── checkin.html         # 打卡结果页面模板
│   ├── profile.html         # 个人信息页面模板
│   └── rank.html            # 打卡排行榜模板
├── pages/                   # WebUI 页面
│   └── dashboard/           # 数据看板页面
│       ├── index.html       # 页面结构
│       ├── style.css        # 页面样式
│       └── app.js           # 页面逻辑
└── data/                    # 运行时数据（自动生成）
    └── astrbot_plugin_group_manager/
        ├── stats.json       # 统计数据
        ├── admins.json      # 管理员数据
        ├── checkins.json    # 打卡数据
        └── reports.json     # 举报数据
```

---

## 核心文件说明

### 1. main.py

插件主文件，包含 `GroupManagerPlugin` 类，继承自 `Star`。

#### 主要模块：

| 模块 | 功能说明 | 关键函数/方法 |
|------|----------|---------------|
| **数据持久化** | 统计、管理员、打卡、举报数据的加载与保存 | `_load_stat_data`, `_save_stat_data`, `_load_report_data`, `_save_report_data` 等 |
| **消息事件处理** | 群消息监听与命令分发 | `on_group_message` |
| **菜单系统** | 分类菜单、子菜单构建与格式对齐 | `_build_menu`, `_build_category_menu`, `_pad_to_width`, `_display_width` |
| **数据统计** | 群成员活跃数据统计 | `_record_user_active`, `_record_join`, `_get_daily_active_count` |
| **打卡功能** | 每日打卡、连续打卡、排行榜 | `_do_checkin`, `_handle_checkin`, `_build_checkin_rank` |
| **举报功能** | 举报会话状态机、举报记录管理 | `_start_report_menu`, `_handle_report_session`, `_add_report`, `_check_report_limit` |
| **管理员功能** | 群管理员增删查 | `_add_group_admin`, `_remove_group_admin`, `_build_admin_list` |
| **Web API** | 供 WebUI 调用的 RESTful 接口 | `api_get_stats`, `api_get_groups`, `api_get_checkin`, `api_profile`, `api_reports` |
| **权限控制** | 管理员校验、群黑白名单 | `_is_admin_user`, `_check_user_admin`, `_is_group_allowed` |

#### 关键设计：

- **节流写盘**: 统计数据采用 30 秒节流，避免每条消息都写盘
- **菜单缓存**: 菜单内容 5 秒内复用，避免重复构建
- **模板缓存**: HTML 模板加载后缓存，避免重复读盘
- **会话状态机**: 举报流程使用状态机模式管理多步交互
- **数据节流**: 举报数据保存同样支持节流机制

---

### 2. pages/dashboard/ - WebUI 数据看板

#### index.html

页面结构，包含：
- **侧边栏导航**: 数据概览、打卡排行、数据趋势、活跃成员、个人信息、举报记录、关于
- **顶部栏**: 页面标题、群选择器、刷新按钮
- **内容区**: 各页面的 section 容器，通过 `.active` 类切换显示

#### style.css

页面样式，采用亮色主题，卡片式布局。
- `.stat-card` / `.stat-card-mini`: 统计卡片
- `.data-table`: 数据表格
- `.tag.status-pending/resoled/rejected`: 状态标签
- `.btn`: 按钮样式

#### app.js

前端逻辑，使用原生 ES 模块开发。

| 函数 | 功能 |
|------|------|
| `init()` | 初始化，绑定事件，加载数据 |
| `bindNav()` | 绑定侧边栏导航切换 |
| `switchPage(page)` | 切换页面 |
| `loadGroups()` | 加载群列表 |
| `loadGroupData()` | 加载群统计数据 |
| `loadCheckinData()` | 加载打卡数据 |
| `loadProfile()` / `renderProfile()` | 个人信息加载与渲染 |
| `bindReports()` | 举报功能事件绑定（事件委托） |
| `loadReports()` | 加载举报记录列表 |
| `escapeHtml()` | HTML 转义，防 XSS |

---

### 3. assets/ - HTML 模板

用于 `html_render` 生成图片消息：

| 模板 | 用途 | 数据字段 |
|------|------|----------|
| `checkin.html` | 打卡结果图片 | name, streak, total, time, status, coins_earned, total_coins |
| `profile.html` | 个人信息图片 | name, checkin, coins, role, reported, muted, messages, sleep, streak |
| `rank.html` | 打卡排行榜图片 | users[]: {qq, name, days, streak} |

---

### 4. _conf_schema.json

配置项定义，共 7 个配置分组：

| 分组 | 说明 | 主要配置项 |
|------|------|-----------|
| `access_config` | 访问权限 | 群白名单、群黑名单、管理员白名单、严格白名单模式 |
| `menu_config` | 菜单配置 | 触发词、标题、底部提示、提示语 |
| `menu_modules` | 模块开关 | 入群欢迎、数据统计、个人信息、打卡、功能介绍、举报、管理功能 |
| `checkin_config` | 打卡配置 | 开关、成功/重复提示、排行榜人数、金币奖励、连续奖励 |
| `report_config` | 举报配置 | 开关、冷却时间、每日上限 |
| `welcome_config` | 入群欢迎 | 欢迎消息模板、是否私聊 |
| `stat_config` | 统计配置 | 开关、日活时段、数据保留天数 |

---

## 数据结构

### 举报记录 (reports.json)

```json
{
  "groups": {
    "group_id": {
      "records": [
        {
          "id": 1,
          "reporter_id": "举报人ID",
          "reporter_name": "举报人昵称",
          "target_id": "被举报人ID",
          "target_name": "被举报人昵称",
          "reason": "举报理由",
          "status": "pending", // pending / resolved / rejected
          "created_at": 1234567890,
          "handled_at": 0,
          "handler": ""
        }
      ]
    }
  },
  "next_id": 2
}
```

### 打卡数据 (checkins.json)

```json
{
  "groups": {
    "group_id": {
      "users": {
        "user_id": {
          "count": 10,
          "streak": 5,
          "last_date": "2024-01-01",
          "last_time": 1234567890,
          "user_name": "昵称",
          "coins": 100
        }
      }
    }
  }
}
```

### 统计数据 (stats.json)

```json
{
  "groups": {
    "group_id": {
      "group_name": "",
      "member_count": 0,
      "join_count": 0,
      "active_users": {
        "user_id": {
          "user_name": "",
          "custom_name": "",
          "first_seen": 0,
          "last_seen": 0,
          "message_count": 0,
          "daily_active": {}
        }
      },
      "messages": {},
      "first_seen": 0
    }
  },
  "join_records": {}
}
```

---

## Web API 接口

所有接口路径前缀: `/astrbot_plugin_group_manager/`

| 接口 | 方法 | 说明 | 参数 |
|------|------|------|------|
| `groups` | GET | 获取群列表 | - |
| `stats` | GET | 获取群统计数据 | group_id |
| `checkin` | GET | 获取打卡数据 | group_id |
| `profile` | GET/POST | 查看/修改用户信息 | group_id, user_id |
| `reports` | GET/POST/DELETE | 举报记录管理 | group_id, status, id, action |

---

## 开发约定

1. **缩进**: Python 使用 4 空格，JS/CSS/HTML 使用 2 空格
2. **命名**: Python 用蛇形命名，JS 用驼峰命名，CSS 用连字符
3. **错误处理**: 所有异步操作需 try/catch，避免页面卡死
4. **事件绑定**: 动态生成元素使用事件委托，不用内联 onclick
5. **XSS 防护**: 用户输入的文本渲染时必须经过 escapeHtml
6. **数据持久化**: 频繁写入的数据需加节流机制
7. **注释**: 关键函数需有功能说明，复杂逻辑需注释

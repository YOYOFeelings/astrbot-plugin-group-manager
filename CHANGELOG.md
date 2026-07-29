# 更新日志

本文件记录了群管理器（Group Manager）插件的所有重要变更。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

---

## [1.2.0] - 2026-07-29

### 重大变更：全面迁移到 SQLite 存储

- **统一数据访问层**：新增 `db_manager.py`，提供 SQLite 统一数据访问（单例 + WAL + 连接池）
- **自动迁移脚本**：新增 `migrate.py`，首次启动自动将旧 JSON 数据迁移到 SQLite，并备份到 `data/<plugin>/json_backup/`
- **所有模块适配 SQLite**：
  - `checkin.py` / `sleep.py` / `stat.py` / `report.py` / `sensitive.py` / `log_manager.py` / `config_manager.py` / `data_manage.py`
  - 内存数据结构保持向后兼容，业务逻辑零侵入改动
- **新增数据表**：`admins` / `admin_sessions` / `checkin_users` / `sleep_sessions` / `sleep_user_stats` / `stat_active_users` / `stat_daily_active` / `stat_join_records` / `reports` / `sensitive_*` / `private_config_groups` / `system_logs` / `plugin_kv` / `kv_store`
- **性能优化**：启用 WAL 模式、`synchronous=NORMAL`、`cache_size=-20000`，支持高并发读写
- **数据管理**：卸载钩子同时清理 SQLite 表与历史 JSON 文件

### 改进

- 统一 `_conf_schema.json` 类型（移除不支持的 `array`，改用 `list`）
- 日志管理修复（`_cleanup_expired` → `cleanup_expired`）
- WebUI 图片生成加速（采用 JPEG + device_scale_factor=2）
- 系统日志改用 SQLite 关系表，支持高效筛选/导出/统计

## [1.1.0] - 2025-07-29

### 新增功能

- **个人设置配置页面**：WebUI 新增个人设置页面，用户可自行管理偏好配置
- **数据趋势图表**：WebUI 数据概览页新增趋势图表展示，支持多维度数据可视化
- **深色模式支持**：WebUI 全面支持深色/浅色主题切换，自动跟随系统偏好
- **独立 WebUI 登录页**：新增独立 WebUI 登录页面（login.html），支持令牌认证访问
- **睡眠作息独立 WebUI 路由**：独立 WebUI 新增 `/api/sleep` 和 `/api/sensitive` 路由，补全功能覆盖

### 打卡稳定性修复

- **增加重试机制**：打卡发送失败后自动重试，图片发送采用 2 次重试策略（间隔 1 秒）
- **并发锁优化**：打卡操作增加并发锁（`_checkin_lock`），TTL 3 秒内同一用户重复打卡直接返回缓存结果
- **异常捕获**：打卡消息处理全链路 try/except 保护，异常时向用户反馈"打卡处理失败，请稍后重试"
- **全局异常防护**：`on_group_message` 中打卡处理增加独立 try/except，单点失败不影响后续消息处理

### 睡眠作息页面修复

- **配置保存逻辑修复**：睡眠作息配置保存逻辑修复，确保 WebUI 设置页修改正确同步到后端
- **API 异常处理**：睡眠作息 API（`api_sleep`）增加完整的异常捕获和 JSON 错误响应
- **边界场景处理**：重复晚安消息采用 ignore/update_open/create_new 三种策略可配置
- **孤立早安处理**：未闭合睡眠会话的早安消息支持 warn_only/create_closed_session 两种策略

### 敏感词功能增强

- **API 异常处理**：敏感词管理 API（`api_sensitive`）增加完整的异常捕获和错误反馈
- **错误反馈**：敏感词操作失败时返回结构化错误信息，包含错误类型和详细描述
- **阶梯禁言完善**：三次违规阶梯禁言（60s / 300s / 3600s）逻辑经过充分测试

### 私信发送优化

- **多渠道发送策略**：私信发送采用四级 fallback 机制
  1. 缓存会话（管理员会话中记录的 private 通道）
  2. 框架 API（`context.send_private_message`）
  3. 平台遍历（遍历所有平台实例的 `send_private_msg` / `send_private_message` / `call_action`）
  4. 群会话遍历（遍历所有群的 bot client 的 `call_action`）
- **私信回复改用 event.send**：私信模块从 `yield MessageEventResult` 改为 `await event.send(MessageChain().message(text))`，解决私信无回复问题
- **移除强制 `/` 前缀**：私信命令支持有/无斜杠两种方式（`菜单` 和 `/菜单` 均可用）

### 举报功能改造

- **改为禁言处理**：举报通过后默认执行禁言操作（`default_mute_minutes: 30`），替代原先的单纯警告
- **通知被举报人原因**：禁言/警告消息中明确告知被举报人举报原因，支持模板化消息内容
- **支持私信+群聊通知**：`mute_notify_method` 和 `warn_method` 支持 `private`/`group`/`both` 三种通知方式
- **快速举报优化**：支持三种快速举报方式：
  - `举报 @用户 理由`（艾特方式）
  - `举报 QQ号 理由`（QQ号方式）
  - 回复消息 + `举报 理由`（回复方式）
- **管理员通知增强**：收到举报时自动通知管理员（可配置），支持私信和邮件两种通知渠道
- **举报冷却与上限**：新增举报冷却时间（默认 60 秒）和每日举报上限（默认 5 次）配置

### 数据显示 UI 优化

- **统计卡片布局**：WebUI 数据概览页采用卡片式布局，核心指标一目了然
- **间距调整**：统一使用一致的间距标准，页面布局更加协调
- **图标添加**：统计卡片和功能模块添加 SVG 图标，提升视觉辨识度
- **SVG pointer-events 修复**：所有按钮内 SVG 图标设置 `pointer-events: none`，彻底解决点击无响应问题
- **事件委托优化**：举报列表等动态元素改用 `closest('[data-action]')` 替代 `instanceof HTMLElement` 判断
- **深色模式适配**：所有卡片、表格、标签样式均适配深色模式

### 代码质量

- **异常处理完善**：所有异步操作增加 try/catch 保护，关键路径异常时向用户反馈
- **并发安全优化**：数据写入采用节流机制（30 秒间隔），会话状态字典统一管理避免多份数据不一致
- **API 双格式兼容**：所有 POST API 同时支持 form 和 JSON 两种请求格式
- **模块化解耦**：将主入口拆分为 11 个独立功能模块（base/checkin/report/welcome/menu/private/data_manage/web_api/sensitive/sleep/stat），每个模块职责清晰
- **API 路由三处同步**：新增 API 同步修改 `web_api.py` + `main.py` + `standalone_webui.py` 三处
- **AI 必读规则**：main.py 顶部和 USER_PREFERENCES.md 新增 AI 必读规则，防止开发时重复踩坑

---

## [1.0.0] - 2025-07-15

### 初始版本

- 基础菜单系统（触发词 + 分类菜单 + 子菜单）
- 数据统计模块（群成员活跃统计、消息计数）
- 打卡系统（每日打卡、连续打卡、排行榜图片）
- 管理员功能（群管理员增删查）
- 入群欢迎（欢迎消息、@消息通知）
- WebUI 数据看板（基础统计页面）
- 配置 schema（`_conf_schema.json`）支持可视化配置
- 多平台支持（aiocqhttp / qq_official / telegram / discord / lark）

---

## 版本规划

### [1.2.0] - 规划中

- 更多统计图表类型（饼图、折线图、柱状图）
- 自定义欢迎消息编辑器（拖拽模板变量）
- 打卡成就系统（徽章、称号）
- 多语言支持
- WebUI 数据导出（CSV/Excel）

---

## 版本说明约定

- **新增功能**：新的功能或特性
- **修复**：修复已知的 Bug
- **增强**：对现有功能的改进和优化
- **变更**：对现有功能的破坏性变更
- **移除**：移除的功能

---

<p align="center">
  <strong>保持更新，持续迭代</strong>
</p>
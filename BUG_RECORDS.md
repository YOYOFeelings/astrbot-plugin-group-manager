# 踩坑记录

> 记录开发过程中遇到的所有问题和解决方案，避免重复踩坑。

---

## 1. WebUI 页面卡住、导航点不动

### 现象
添加举报功能后，WebUI 页面一直停在"加载中"状态，侧边栏导航点击无反应，数据也加载不出来。

### 原因
`app.js` 中存在**两个同名的 `escapeHtml` 函数**：
- 第 237 行：原来的版本（用 DOM 元素转义）
- 第 437 行：添加举报功能时新增的版本（用正则替换，更完善）

因为脚本是作为 **ES 模块**加载的（`<script type="module">`），重复的函数声明会导致**整个模块解析失败**，JS 完全不执行。

### 解决方案
1. 删除重复的函数，保留功能更完善的那个（正则替换版本，支持 null/undefined 处理）
2. 给 `init()` 函数增加错误捕获，每个绑定步骤独立 try/catch，避免单点失败导致全页面瘫痪

### 教训
- 添加新功能时，先搜索是否已有同名函数/变量
- ES 模块中重复声明会导致整个脚本失效，错误比想象中严重
- 初始化函数必须有容错机制，某个功能失败不能影响其他功能

---

## 2. 内联 onclick 事件无法调用模块函数

### 现象
举报记录页面的"处理"、"驳回"、"删除"按钮点击没反应。

### 原因
按钮用内联 `onclick="handleReport(...)"` 绑定事件，但 `handleReport` 函数定义在 ES 模块内部，是**模块作用域**，全局 `window` 上访问不到，所以点击报错。

### 解决方案
改用**事件委托**：
- 在父容器 `#reportsList` 上绑定一次 `click` 事件
- 按钮上用 `data-action` 和 `data-id` 存参数
- 点击时通过 `e.target.dataset` 读取参数，判断动作

### 教训
- ES 模块内的函数默认不是全局的，内联 onclick 调不到
- 动态生成的元素优先用事件委托，不用一个个绑
- 用 `data-*` 属性传参比字符串拼接 onclick 安全得多

---

## 3. 个人信息页面缺少元素导致 JS 报错

### 现象
导航切换失效，数据加载不出来。

### 原因
`renderProfile()` 函数里给 `profileReports` 元素赋值，但 HTML 中根本没有这个元素（加举报功能时忘了加），导致 `document.getElementById('profileReports')` 返回 `null`，赋值时抛错，中断了后续执行。

### 解决方案
在 HTML 的个人信息页面加上"被举报次数"统计卡片，确保 `profileReports` 元素存在。

### 教训
- JS 里用 `getElementById` 前最好判空，或者用可选链
- 加新功能时要同步检查对应的 DOM 元素是否齐全
- 一个页面的 JS 报错可能影响整个应用的初始化流程

---

## 4. api_reports 函数 jsonify 未定义

### 现象
调用举报接口时报 500 错误。

### 原因
`api_reports` 函数里只导入了 `request`，忘了导入 `jsonify`，用到的时候直接报错。

```python
# 错误写法
from quart import request

# 正确写法
from quart import request, jsonify
```

### 解决方案
在函数顶部补充 `jsonify` 导入。

### 教训
- 每个 API 函数都要检查用到的导入是否齐全
- 写新函数时复制旧函数的导入部分不容易漏

---

## 5. 互动功能菜单格式不对齐

### 现象
"举报"两个字后面空了一大截，导致下面的功能项对不齐。

### 原因
`_pad_to_width` 函数用全角空格填充宽度，但计算填充数量时有误：

```python
# 错误：直接用 pad_width 当作填充个数
pad_count = pad_width

# 正确：全角空格宽度是2，所以要除以2
pad_count = pad_width // 2 + (1 if pad_width % 2 else 0)
```

"举报"是 4 宽度，目标 8 宽度，差 4 宽度，应该补 2 个全角空格（每个占 2 宽度），结果补了 4 个，所以多出一倍的空格。

### 解决方案
修正 `_pad_to_width` 函数，按全角空格宽度（2）来计算填充数量。

### 教训
- 全角字符宽度是 2，半角是 1，填充时注意换算
- 涉及到字符宽度的要多测几种不同长度的文字

---

## 6. 缺少 jsonify 导入导致 API 报错

### 现象
举报相关的 Web API 调用失败。

### 原因
`api_reports` 函数中使用了 `jsonify` 但没有导入。

### 解决方案
在函数内补充导入：`from quart import request, jsonify`

### 教训
- 每个独立的 API 函数都应该自己导入需要的东西，不要依赖外部
- 写完 API 要实际调用测一下

---

## 7. bridge.ready() 失败导致初始化中断

### 现象
页面有时卡住，导航完全不可用。

### 原因
`init()` 函数开头直接 `await bridge.ready()`，如果 bridge 没注入或 ready 失败，后面的代码都不执行了。

### 解决方案
1. 先判断 bridge 和 bridge.ready 是否存在
2. 用 try/catch 包起来，失败了打印警告但继续执行
3. 每个绑定步骤都独立 try/catch，确保导航等基础功能一定可用

### 教训
- 外部依赖（bridge、第三方库）不能保证一定可用，要做防御性编程
- 初始化函数要分层，核心功能（导航、基础交互）和可选功能（数据加载）分开，可选的失败了不影响核心

---

## 8. GET 请求中不必要的 await request.form

### 现象
（潜在问题，未实际触发但代码中存在）

### 原因
`api_profile` 函数中，GET 请求里也写了 `await request.form`，GET 请求没有 form body，虽然不一定报错但没必要，而且可能在某些情况下导致挂起。

### 解决方案
GET 方法只用 `request.args`，POST 才用 `request.form`，分开写。

### 教训
- GET 和 POST 的参数获取方式要分开处理
- 不要为了图省事在 GET 里也读 form

---

## 9. 改了源码但忘记重新打包

### 现象
代码明明修了，但用户说问题还在，界面还是点不动。

### 原因
只修改了源码文件，没有重新生成 zip 安装包。用户安装的还是旧版的 zip，所以修复不生效。

### 解决方案
每次修改完代码并验证通过后，必须重新打包，生成新的 zip 文件给用户。

### 教训
- **修改代码 ≠ 修复生效**，必须重新打包并让用户重新安装
- 打包前要验证代码语法正确（JS 用 `node --check`，Python 用 `ast.parse`）
- 打包后要用 `unzip -l` 确认文件列表正确

---

## 10. 目录下存在多个 zip 导致混乱

### 现象
工作目录下有多个 zip 文件（备份、旧版本等），容易搞混哪个是最新的。

### 原因
打包时保留了旧的备份 zip，没有及时清理。

### 解决方案
- 目录下只保留一个最新的 `astrbot_plugin_group_manager.zip`
- 旧版本可以移到 `tmp/zips/` 之类的归档目录，不要放在根目录
- 用户明确要求：根目录下不允许存在两个 zip

### 教训
- 打包时直接覆盖旧的 zip，不要留备份（或备份到其他目录）
- 保持工作目录整洁，避免混淆

---

## 11. 艾特提取只检查 qq 属性，多平台不兼容

### 现象
举报时艾特用户没反应，识别不到被举报人。

### 原因
`_extract_target_from_event` 函数只检查 `comp.qq` 属性来获取艾特的用户 ID。但不同平台的 At 组件属性名不一样：
- QQ 平台用 `qq`
- 有的平台用 `target`
- 还有的用 `uid`、`user_id`、`id`

只检查 `qq` 导致非 QQ 平台艾特提取失败。

### 解决方案
1. 改名为 `_extract_at_target`，循环检查多个属性名：`qq`、`target`、`uid`、`user_id`、`id`
2. 名字也多检查几个属性：`name`、`display`
3. 同时新增 `_extract_reply_target` 函数，支持从回复消息中提取被回复的用户

### 教训
- 跨平台的消息组件属性名不统一，不能只测一个平台
- At 组件的 ID 属性名至少要兼容 `qq`、`target`、`uid` 这几种常见的

---

## 12. 举报流程太复杂，用户不会用

### 现象
用户反馈"无法正常举报"，需要点好几步才能提交。

### 原因
原来的举报流程是会话状态机，要走 5 步：
1. 发"举报" → 显示菜单
2. 选"1" → 选择举报方式
3. 艾特/输QQ号 → 确认被举报人
4. 输理由 → 确认信息
5. 发"确认" → 提交

步骤太多，容易迷路，而且艾特识别还有问题就更难用了。

### 解决方案
增加**快速举报**功能，支持三种方式直接举报：
1. `举报 @用户 理由` → 直接提交
2. 回复某条消息 + `举报 理由` → 举报被回复的人
3. `举报 QQ号 理由` → 用QQ号举报

只有发"举报"两个字不带任何参数时，才进入原来的多步会话菜单。

### 教训
- 核心功能要提供"一键操作"的快捷方式
- 会话状态机适合复杂流程，但常用操作应该有捷径
- 参考仓库的实现方式往往是经过验证的，优先借鉴

---

## 13. Python 类中重复方法名导致覆盖

### 现象
举报功能报错：`TypeError: cannot unpack non-iterable NoneType object`

### 原因
类中定义了两个同名方法 `_extract_at_target`：
- 第 1539 行：举报功能用的，返回 `(user_id, user_name)` 元组
- 第 1652 行：管理员功能用的，返回单个 `user_id` 或 `None`

Python 类的方法是按定义顺序赋值的，**后面的会覆盖前面的**。所以调用 `_extract_at_target` 时实际执行的是第二个版本，它返回 `None` 而不是元组，解包时报错。

### 解决方案
把举报功能的方法改名为 `_extract_at_user`，避免与管理员功能的 `_extract_at_target` 重名。

### 教训
- **加新方法前一定要搜一下有没有同名的**，Python 类里重名方法不会报错，只会默默覆盖
- 不同功能的工具方法最好加上功能前缀，比如 `_report_extract_at`、`_admin_extract_at`
- 这和 JS 里重复函数导致模块挂掉是一类问题，都是"重名"惹的祸

---

## 14. At 组件 type 判断错误导致艾特提取失败

### 现象
举报时明明艾特了用户，但还是提示"请艾特被举报人，或输入对方QQ号"。日志里能看到 `[At:3040188580]`，说明艾特消息确实存在。

### 原因
`_extract_at_user` 函数里先判断 `comp.type == "At"`，但实际 At 组件的 `type` 属性值不是字符串 `"At"`（可能是枚举类型或者别的格式），导致判断失败，跳过了所有 At 组件。

而原来能工作的 `_extract_at_target` 函数**根本不检查 type**，直接判断有没有 `qq` 属性，所以能正常工作。

### 解决方案
去掉 `type == "At"` 的判断，直接通过"有没有 qq/target/uid 等 ID 属性"来识别 At 组件。学原来能工作的写法，不要自己加多余的判断。

### 教训
- **不要自己发明判断逻辑，先抄能工作的代码**
- 消息组件的 type 可能不是纯字符串，直接用属性存在性判断更靠谱
- 跨平台兼容性：靠属性特征判断比靠 type 判断更稳

---

## 15. WebUI 举报按钮点击没反应（请求格式不匹配）

### 现象
举报记录页面点击"处理"、"驳回"、"删除"按钮没反应，控制台也没报错。

### 原因
前端 `bridge.apiPost` 是用 **JSON body** 发请求的，但后端 `api_reports` 函数里只从 `await request.form` 读参数。JSON 请求的 `request.form` 是空的，所以读不到 `id` 和 `action`，参数校验失败返回错误，但前端没正确显示错误。

### 解决方案
让 API 同时支持 form 和 JSON 两种格式：
```python
post_data = {}
try:
    json_data = await request.get_json(silent=True)
    if json_data and isinstance(json_data, dict):
        post_data = json_data
except Exception:
    pass
try:
    form = await request.form
    if form:
        for k, v in form.items():
            post_data.setdefault(k, v)
except Exception:
    pass
```
然后从 `post_data` 里读参数。

### 教训
- **API 要同时兼容 form 和 JSON**，尤其是前端用的是第三方 bridge，不确定它发什么格式
- 出错了一定要有提示，不能静默失败

---

## 16. 前端 API 调用要支持双模式（沙箱内/独立端口）

### 现象
把 WebUI 改成独立端口运行后，原来的 `bridge.apiGet / bridge.apiPost` 不能用了，因为独立模式下没有 `AstrBotPluginPage` bridge 对象。

### 解决方案
封装一层 `apiGet / apiPost` 函数，自动判断运行模式：
- 有 `window.AstrBotPluginPage` → 用 bridge（沙箱内模式）
- 没有 → 用 `fetch` 直接调 `/api/xxx`（独立端口模式）

这样同一套前端代码在两种环境下都能用。

### 教训
- **做独立 WebUI 时，前端一定要做双模式兼容**，不能假设永远在 AstrBot 面板里
- 封装统一的 API 调用层，不要在业务代码里直接用 bridge

---

## 17. 举报会话字典两份不互通导致菜单失效

### 现象
发送「举报」进入多步菜单后，后续消息全部无响应，举报流程卡死。

### 原因
模块化拆分时，`main.py` 里声明了 `self._report_sessions = {}`（插件实例），用于在消息路由时判断是否处于举报会话；而 `ReportModule._start_report_menu` 里把会话写入了 `self._report_sessions`（模块实例）。**两个字典同名但属于不同对象，互不通信**：
- 写入：写到了 `ReportModule._report_sessions`
- 检查：查的是 `plugin._report_sessions`（永远为空）

所以路由判断永远走不到 `_handle_report_session`，举报菜单形同虚设。

### 解决方案
统一使用 `self.report_module._report_sessions`，删除 `main.py` 中冗余的 `self._report_sessions` 声明。所有读写都指向模块实例的那一份字典。

### 教训
- 模块化拆分时，**会话状态这类"共享字典"必须只有一份**，要么全在模块、要么全在插件，不能两边各放一份
- 同名属性在不同对象上不会报错，只会默默失效，是最难查的 bug 之一
- 拆分后必须梳理一遍"谁读、谁写"对应的是不是同一个对象

---

## 18. WebUI 举报按钮点击 SVG 图标无反应

### 现象
举报列表的「处理/驳回/删除」按钮，点好几次才弹一次，多数时候没反应。

### 原因
事件委托里用了 `e.target instanceof HTMLElement` 做类型守卫。按钮里嵌了 SVG 图标，点击图标时 `e.target` 是 `SVGElement`（继承自 `Element`，但**不是** `HTMLElement` 的实例），守卫直接 return，处理器跳过。

只有精确点到按钮文字或边缘（HTMLElement 区域）才会触发，所以表现为"点几下才弹一次"。

### 解决方案
改用 `e.target.closest('[data-action]')` 向上查找带 `data-action` 的按钮元素，不再依赖 `instanceof` 判断。无论点到按钮、SVG、还是内部 span，都能正确响应。

### 教训
- 事件委托里**不要用 `instanceof HTMLElement`**，SVG/路径元素会漏掉
- 用 `closest('[data-action]')` 或 `closest('button')` 向上查找最稳，能覆盖所有子元素
- "点几次才生效"基本就是事件目标判定问题，优先查 target 类型守卫

---

## 19. 私信用 yield + MessageEventResult 不回复

### 现象
私信发送「/菜单」后，机器人显示"对方正在输入"，但最终没有任何回复，菜单出不来。

### 原因
`on_private_message` 写成 async generator，里面 `yield self._build_menu_private(event)`（返回 `MessageEventResult`），`main.py` 再 `async for result in ...: yield result` 转发。

群聊里同样的 yield 写法能工作，但**私信场景下框架对 yield 出来的 `MessageEventResult` 处理不一致**，可能因为私信没有"群上下文"，yield 的结果被框架忽略，导致只显示"正在输入"却不发送任何内容。

另外旧代码强制要求 `/` 前缀、且 `except` 块静默吞掉异常，无任何反馈，让问题更难定位。

### 解决方案
1. **改用 `await event.send(MessageChain().message(text))` 直接发送**，不依赖 yield。参考 `report.py` 里 `_start_report_menu` 的写法（一直是这么做的，所以群内菜单一直正常）。
2. 所有 `_build_xxx_private` 方法改为返回纯文本字符串，主入口统一通过 `_send_text` 发送。
3. `main.py` 里的 handler 改成 `await self.private_module.on_private_message(event)`，不再是 async generator。
4. 移除强制 `/` 前缀，支持有/无斜杠两种方式（`菜单` 和 `/菜单` 都行）。
5. `except` 块里给用户反馈"处理消息时出错"，不再静默吞掉。

### 教训
- **私信回复优先用 `await event.send(MessageChain().message(text))`**，比 yield `MessageEventResult` 可靠
- 群聊能用的 yield 写法，搬到私信不一定能用，私信上下文和群聊不同
- 异常处理不能只 log 不反馈，用户根本不知道发生了什么
- 命令前缀别强制要求 `/`，要兼容无前缀的写法
- 改写时参考代码库里**已经在用且能工作**的写法（report.py 的 event.send），比自己发明稳

---

## 20. zip 命名不规范导致目录混乱

### 现象
重新打包时给 zip 加了版本号后缀（`_v2`、`_v3`），根目录下出现多个 zip，违反用户偏好。

### 原因
自作主张加版本号区分迭代，没遵守 USER_PREFERENCES.md 第 10 条「根目录下只允许存在一个最新的 zip」。

### 解决方案
统一命名为 `astrbot_plugin_group_manager.zip`，每次打包直接覆盖旧的，不留版本号后缀，不保留旧 zip。

### 教训
- **打包前先读 USER_PREFERENCES.md**，用户偏好里有明确的命名和目录规则
- zip 命名固定为 `astrbot_plugin_group_manager.zip`，不加任何后缀
- 旧 zip 直接覆盖，不保留备份（如需归档移到其他目录）

---

## 21. 禁言不生效：context.set_group_ban 不存在

### 现象
WebUI 处理举报时输入禁言时长，提示"禁言成功"，但实际群里被举报人没被禁言。用户反馈"很久了还没修复"。

### 原因
`_mute_user` / `_unmute_user` / `_kick_user` 调用的是 `self.context.set_group_ban(umo_str, user_id, duration)`，但 **AstrBot 的 `Context` 类根本没有 `set_group_ban` 方法**。

`context` 只负责事件分发、消息发送等高层 API，禁言/踢人这类需要 OneBot 协议的能力必须通过 `aiocqhttp` 平台实例的 `client.call_action(...)` 走。所以调用时直接抛 `AttributeError`，被 `try/except` 吞掉后返回 `False`，但前端没正确展示失败原因。

另外第一个参数传的是 `umo_str`（unified_msg_origin，形如 `aiocqhttp:GroupMessage:123456789`），而 OneBot 协议需要的是数字 `group_id`，所以即使有这个方法也调不对。

### 解决方案
1. 通过 `self.context.platform_manager.get_insts()` 遍历平台实例，找到 `name == "aiocqhttp"` 的那个，调用 `inst.get_client()` 拿到底层 client。
2. 从 `umo_str` 解析出 `group_id`（按 `:` 切分取最后一段数字）。
3. 调用 `client.call_action("set_group_ban", group_id=int, user_id=int, duration=int)`，参数名严格按 OneBot 11 协议。
4. 解禁传 `duration=0`；踢人用 `set_group_kick`，参数多加一个 `reject_add_request=False`。

### 教训
- **AstrBot 的 `Context` 不包含群管操作**（禁言/踢人/撤回），这些必须走平台 client
- 参考其他能工作的插件（如 `astrbot_plugin_daily_qun`、`astrbot_plugin_group_aip_review`）的禁言写法：都是 `client.call_action("set_group_ban", ...)`
- `umo_str` 是字符串会话标识，不是 `group_id`，需要按 `:` 解析
- API 失败必须给前端反馈，不能静默吞掉，否则用户以为"成功"了

---

## 22. 数据管理"修改"弹窗不加载数据

### 现象
数据管理页面点击"修改"按钮，弹窗打开后所有字段都是空的或默认 0，没预填当前用户的实际数据。

### 原因
`openDmEditModal` 是同步函数，直接用 `dmFieldHtml(...)` 渲染默认空值的 input，**根本没去后端拉取当前用户的实际数据**。

### 解决方案
1. 后端 `data_manage.py` 新增两个 GET 接口：`get_user_stat`、`get_user_checkin`，根据 `group_id` + `user_id` 返回单用户的实际数据。
2. 前端 `openDmEditModal` 改为 `async`：
   - 先渲染骨架（默认值）并立刻打开 modal，避免点击后无响应
   - 再 `await apiGet('data-manage', { action: 'get_user_stat'/'get_user_checkin', ... })` 拉数据
   - 拉到后用 `setVal(key, val)` 回填到对应 input

### 教训
- 任何"编辑"弹窗都必须先拉取已有数据预填，不能只渲染空表单
- 先打开 modal 再异步拉数据，比"等数据回来再开"体验好（不会卡顿）
- 后端配套提供"取单条记录"的接口，比让前端从列表缓存里找稳

---

## 23. 警告改为私信通知

### 现象
处理举报勾选"是否警告"后，警告消息发到群里，被警告人可能看不到/没私信提示，体验差。

### 原因
`_warn_user` 用 `self.context.send_message(umo_str, ...)` 把警告发到了群聊。

### 解决方案
改为 `await self._send_private_message(str(user_id), msg)` 通过私信发送警告。即使被举报人不在群里也能收到通知，且不污染群聊。

### 教训
- "警告"是对个人的提醒，应该私信而不是群发
- 复用已有的 `_send_private_message`（基类方法），不要重新发明轮子

---

## 24. 举报按钮 SVG 拦截点击事件

### 现象
举报列表的图标按钮要点好几下才弹一次，点 SVG 内部无效。

### 原因
事件委托里 `e.target` 是 SVG 元素，虽然之前用 `closest('[data-action]')` 修过一次能找到按钮，但 SVG 元素本身也会捕获 pointer 事件，导致 hover/focus 状态不一致、点击区域混乱。

### 解决方案
1. CSS 里给 `.icon-btn svg { pointer-events: none; }`，让 SVG 子元素不拦截事件，所有点击都落到按钮本身。
2. 在举报列表上方加一个 `reports-tip-bar` 提示栏（占位布局），把表格往下挪，给按钮留出足够空间，避免和上方的 stats 卡片挤在一起。
3. 加 `meta` 元素显示"共 N 条"，让用户知道列表更新了。

### 教训
- SVG 图标作为按钮子元素时，**给 SVG 设 `pointer-events: none`** 是最彻底的解决方案
- 列表上方加占位布局（提示栏/统计条）能改善点击体验，避免元素挤压
- "点几下才生效"通常都是事件目标判定问题，先查 `pointer-events` 和 `z-index`

---

## 25. 警告发送方式改为可配置（私信/群内/两者）

### 现象
上一版把警告硬编码改为"私信"，用户反馈希望可以自己选择，在 Web 设置里能切换。

### 原因
直接写死 `await self._send_private_message(...)`，没有读配置。

### 解决方案
1. `_conf_schema.json` 的 `report_config` 下新增 `warn_method`（string，默认 `private`，可选 `private`/`group`/`both`）。
2. WebUI 设置页（index.html）"是否默认警告"之后新增「警告发送方式」下拉选择。
3. `_warn_user` 读取 `report_config.warn_method`：
   - `private` → 只发私信
   - `group` → 只发群内（用 `context.send_message(umo_str, ...)`）
   - `both` → 两者都发，任一成功即返回 True

### 教训
- "通知类"行为不要写死，做成可配置项让用户选
- 配置项三件套同步加：`_conf_schema.json`（后端默认值）+ `index.html`（前端表单）+ 业务代码（读取配置）
- 默认值用最稳的选项（私信），不污染群聊

---

## 26. 加入 AI 必读规则（main.py 注释 + USER_PREFERENCES.md）

### 现象
每次新对话 AI 都要重新摸索命名规则、必读文件、强制约束，容易违反（比如上次自作主张加版本号后缀）。

### 原因
缺少一个"硬性入口提示"，AI 不知道有这些规则文件存在。

### 解决方案
1. `main.py` 文件最顶部加「AI 必读」注释块，列出三个必读文件路径 + 强制规则速查。
2. `USER_PREFERENCES.md` 开头加「AI 必读规则」章节，明确"不读不准改"。
3. 强制规则包括：zip 命名、目录整洁、重新打包、中文回复、群管 API 走 aiocqhttp、私信用 event.send、新配置项三件套同步。

### 教训
- 把强制规则写在代码注释和 md 文件最顶部，AI 一打开文件就能看到
- 规则要具体可执行（"命名为 xxx.zip"比"命名规范"好）
- md 和代码注释双向引用，互相指向对方，确保 AI 至少看到一个

---

## 27. StatModule 缺失 _build_personal_info / _build_stat_info / _handle_set_nickname

### 现象
群里发「个人信息」直接报错：`AttributeError: 'StatModule' object has no attribute '_build_personal_info'`，发图功能完全用不了。

### 原因
模块化拆分 `main.py` 时，把 `on_group_message` 里调用 `self.stat_module._build_personal_info`、`self.stat_module._build_stat_info`、`self.stat_module._handle_set_nickname` 都迁过来了，但 **`StatModule` 类里根本没实现这三个方法**。拆分时只搬了调用点，没搬被调用的方法实现，导致运行时 `AttributeError`。

### 解决方案
在 `modules/stat.py` 末尾补全三个方法：
1. `_build_stat_info(event, group_id) -> str`：返回统计文字（被 yield）
2. `_build_personal_info(event, group_id)`：async，加载 profile.html 模板 → 调 `html_render` 生成图片 → `_send_image_no_quote` 发送（直接 await event.send，不 yield）
3. `_handle_set_nickname(event, group_id, user_id, user_name)`：async generator，处理「修改昵称 XXX」「改名 XXX」「设置昵称 XXX」

### 教训
- **模块化拆分时必须检查"调用点搬了，被调用方法搬没搬"** — 这是最容易漏的
- 拆分完用 `grep` 全局搜一下 `self.xxx_module._` 的所有调用，确认每个方法在对应模块里都有实现
- 报 `AttributeError: 'XxxModule' object has no attribute 'yyy'` 时，直接去对应模块文件搜 `def yyy`，没有就是漏搬了

---

## 28. Web 加了 Emoji 提示栏被用户骂

### 现象
为修 SVG 点击问题，在举报列表上方加了带 ℹ️ Emoji 的提示栏（`reports-tip-bar`），用户明确说"我不喜欢 Emoji，你这个不美化你干啥呢"。

### 原因
自作主张加 Emoji 和渐变背景"美化"，违反 USER_PREFERENCES.md 里的用户偏好（用户说话直接、不喜欢花里胡哨）。

### 解决方案
- 移除整个 `reports-tip-bar`（HTML、CSS、JS 三处）
- 保留真正的修复：`pointer-events: none` 给 SVG，避免拦截点击
- 不再加任何 Emoji 和"提示性"占位布局

### 教训
- **不要加 Emoji**，除非用户明确要求
- 不要自作主张"美化"，用户要的是功能能用，不是花哨
- 修 bug 只修 bug 本身（SVG pointer-events），别顺手加一堆周边 UI
- 改之前看 USER_PREFERENCES.md，用户偏好已明确写"不喜欢花里胡哨"

---

## 29. 入群欢迎配置没加到 Web 设置页

### 现象
`_conf_schema.json` 里 `welcome_config` 有完整字段（welcome_message / welcome_group / welcome_private），但 WebUI 设置页只有「模块开关」里的"入群欢迎模块"勾选，没有配置欢迎语内容的地方。

### 原因
加配置项时只加了 schema 没加前端表单，违反"配置项三件套同步"规则。

### 解决方案
在 `index.html` 设置页最前面（举报设置之前）加「入群欢迎设置」区块：
- textarea 绑定 `welcome_config.welcome_message`（支持多行 + 变量提示）
- switch 绑定 `welcome_config.welcome_group`
- switch 绑定 `welcome_config.welcome_private`

### 教训
- 新增配置项必须三件套同步：`_conf_schema.json` + `index.html` 表单 + 业务代码读取
- 检查 schema 里所有 `object` 类型配置，每个字段都要在设置页有对应表单项
- 设置页布局按功能区块组织（入群欢迎 → 举报 → 打卡 → 通知 → WebUI → 菜单 → 模块开关）

---

## 30. 新增功能后必须同步 standalone_webui.py 的 API 路由

### 现象
新增 sleep 和 sensitive 模块后，WebUI 通过 AstrBot Dashboard 访问没问题，但用独立 WebUI 访问时，/api/sleep 和 /api/sensitive 报 404，页面加载不出来。

### 原因
`standalone_webui.py` 里只注册了 profile、reports、report-stats、config、data-manage 等已有 API 的路由。新增模块时只在 `web_api.py` 里加了方法、`main.py` 里加了转发，但**独立 WebUI 的路由表没同步更新**。

`standalone_webui.py` 和 AstrBot Dashboard 是两套独立的路由系统，必须各加各的。

### 解决方案
在 `standalone_webui.py` 的路由注册区补上：
```python
@self.app.route("/api/sleep", methods=["GET", "POST", "OPTIONS"])
async def api_sleep():
    if request.method == "OPTIONS":
        return Response(status=204)
    return await self.plugin.api_sleep()

@self.app.route("/api/sensitive", methods=["GET", "POST", "OPTIONS"])
async def api_sensitive():
    if request.method == "OPTIONS":
        return Response(status=204)
    return await self.plugin.api_sensitive()
```

### 教训
- **新增 API 必须同步改三处**：`web_api.py`（实现）+ `main.py`（转发）+ `standalone_webui.py`（独立路由）
- 改完后用 grep 确认三个地方都有对应 API 的路由
- 独立 WebUI 是个经常被遗忘的地方，每次加新页面/新接口都要检查

---

## 31. 数据管理修改弹窗必须预加载当前数据

### 现象
数据管理点「修改」弹出窗口，所有编辑框都是空的/默认 0，用户不知道原来的值是什么，保存就会覆盖成新的默认值。

### 原因
`openDmEditModal` 是同步函数，直接 `dmFieldHtml(..., defVal)` 渲染空表单，根本没去后端拉取用户的真实数据。

### 解决方案
1. 后端 `data_manage.py` 新增 `get_user_stat` 和 `get_user_checkin` 两个 GET 接口，按 `group_id + user_id` 返回单用户实际数据。
2. 前端 `openDmEditModal` 改为 `async`：
   - 先渲染骨架（默认值）+ 立刻打开 modal（避免点击无响应）
   - 再 `await apiGet('data-manage', { action: 'get_user_stat'/'get_user_checkin' })` 拉数据
   - 拉到后逐个回填到对应 input

### 教训
- **任何"编辑"弹窗都必须先加载已有数据预填**，不能只渲染空表单
- 编辑弹窗里显示的每个字段，后端必须有对应的"取单条记录"接口
- 先开 modal 再异步拉数据，体验比"等数据回来再开"好

---

## 32. 模块化拆分时漏掉被调用的方法实现

### 现象
拆分 `main.py` 为多个模块后，发「个人信息」报错：`AttributeError: 'StatModule' object has no attribute '_build_personal_info'`。

### 原因
拆分时把调用点（`self.stat_module._build_personal_info`）搬过去了，但被调用的方法实现本身没有从 `main.py` 搬到 `stat.py` 里。调用和被调用各在各的地方，一跑就炸。

### 解决方案
在 `stat.py` 末尾补全所有缺失的方法：
- `_build_stat_info` — 返回统计文字
- `_build_personal_info` — 生成个人信息图片并发送
- `_handle_set_nickname` — 处理修改昵称命令

### 教训
- **模块化拆分后，用 grep 全局搜 `self.xxx_module._` 的所有调用点，确认每个方法在对应模块里都有 `def`**
- 报错 `'XxxModule' object has no attribute 'yyy'` 时，直接去对应模块文件搜 `def yyy`，没有就是漏搬了
- 拆分完最好跑一遍所有功能点（哪怕只是触发一下不报错）

---

## 33. 移植大功能时用子任务并行处理，最后做一次全面检查

### 现象
一次性要加睡眠、敏感词、入群管理三个大模块，还涉及前端页面、后端 API、配置 schema、独立 WebUI 路由等多处改动，容易漏改。

### 解决方案
1. 用 `general_purpose_task` 把三个大模块拆成三个独立子任务并行开发
2. 全部完成后，**主任务做一次全面检查**：
   - 导入是否齐全（main.py 里每个模块都 import + 初始化了吗）
   - API 路由是否齐全（web_api.py + main.py 转发 + standalone_webui.py 独立路由）
   - 配置项是否齐全（_conf_schema.json + WebUI 表单 + 业务代码读取）
   - 前端页面是否齐全（侧边栏导航 + 页面区块 + JS 渲染函数 + 样式）
   - 数据保存是否齐全（terminate 里每个模块的 force save）
   - 所有文件语法检查通过
3. 缺的地方统一补上（比如 standalone_webui.py 的 sleep/sensitive 路由就是检查时发现的）

### 教训
- **大功能移植 = 并行开发 + 统一验收**，别一个人慢慢写，容易漏
- 每个子任务完成后都要做语法检查
- 主任务最后必须做一次"全链路检查"：从配置 → 导入 → 初始化 → 事件处理 → API → 前端页面 → 独立 WebUI，一条线走通

---

## 总结：避坑清单

| 类别 | 注意事项 |
|------|----------|
| **JS/前端** | 1. ES 模块中函数不是全局的，内联 onclick 用不了<br>2. 动态元素用事件委托<br>3. DOM 元素获取后要判空<br>4. 重复的函数/变量声明会让整个模块挂掉<br>5. SVG 图标作为按钮子元素时设 `pointer-events:none`，避免拦截 click<br>6. 编辑弹窗必须先拉数据预填，先开 modal 再异步加载体验最好<br>7. **不要加 Emoji 和花里胡哨的提示栏**，用户明确不喜欢 |
| **Python/后端** | 1. 每个函数自己导入需要的依赖<br>2. GET 和 POST 参数获取方式分开<br>3. API 写完要测<br>4. 群管操作（禁言/踢人）必须走 aiocqhttp client.call_action，context 没这些方法<br>5. umo_str 是会话标识不是 group_id，要按 `:` 解析<br>6. 模块化拆分时检查每个 `self.xxx_module._yyy()` 调用，确认 `_yyy` 在对应模块有实现<br>7. 新增 API 必须同步改三处：web_api.py + main.py + standalone_webui.py |
| **菜单格式** | 1. 全角空格宽度是 2，填充数量 = 宽度差 / 2<br>2. 中英文字符宽度不同，要分别计算 |
| **架构设计** | 1. 初始化函数要有容错，单点失败不能全崩<br>2. 核心功能和可选功能分层<br>3. 频繁写入的数据要加节流<br>4. 会话状态字典只能有一份，模块和插件不能各放一份<br>5. 私信回复用 event.send，不用 yield MessageEventResult<br>6. 警告/通知类消息走私信，不污染群聊 |
| **工作流程** | 1. 改完代码必须重新打包，不然用户用的还是旧版<br>2. 根目录只留一个最新 zip，多余的及时清理<br>3. 改之前先读踩坑记录，避免重复踩<br>4. zip 固定命名 astrbot_plugin_group_manager.zip，不加版本号后缀<br>5. 打包前先读 USER_PREFERENCES.md，遵守用户偏好<br>6. 新增配置项三件套同步：schema + 前端表单 + 业务代码 |

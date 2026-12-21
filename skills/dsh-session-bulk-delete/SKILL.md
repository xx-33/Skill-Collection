---
name: dsh-session-bulk-delete
version: 1.0.3
description: >-
  为 DeepSeek Harness（dsh，Electron + Cordis 插件架构）补齐「真正删除会话」和「批量删除会话」的完整方法：
  Host 端本地删除路由、会话右键菜单、工作区/会话右键跳转、侧栏「会话管理」面板（分组、搜索、筛选、多选、
  二次确认、逐条进度、失败汇总），以及可选服务注入、快照订阅和删除后的列表同步。适用于给 dsh 增加会话清理
  能力、扩展客户端面板或右键菜单，或排查插件不加载、菜单项不出现、侧栏入口无反应等问题。不适用于与 dsh
  插件无关的 Web 前端改造，也不适用于只想隐藏会话的场景（官方「归档会话」已足够）。删除不可恢复，
  涉及用户数据时必须先确认范围。
  Keywords: DeepSeek Harness, dsh plugin, Cordis, bulk delete sessions, contextMenus, sidebar panel.
---

# dsh 会话删除 / 批量删除插件

dsh 官方只有「归档会话」：归档只是把会话 id 写进注册表的归档集合，日志仍留在磁盘上，
既能在「全部对话（显示已归档）」里看到，也不释放空间。本技能的做法是写一个 dsh 插件：
Host 端提供真正的磁盘删除路由，客户端提供单删菜单和批量管理面板。

## 何时使用

- 需要给 dsh 增加「真删除会话」能力，或把删除扩展成批量操作
- 需要给 dsh 客户端加侧栏面板入口、右键菜单、跳转类操作
- 现有 dsh 插件出现「加载失败 / 未激活」「菜单项不出现」「侧栏入口点了没反应」，需要按扩展点约定排查
- 需要理解 dsh 的 slot / contextMenus / 会话快照结构

不适用：与 dsh 插件无关的前端改造；仅需归档；没有权限改动 `<DSH_HOME>` 的环境。

## 前置检查

1. 确认 dsh 版本支持 `contextMenus`（0.2.2 起）。旧版没有该服务，插件会整体不加载。
2. 定位两个目录：
   - 应用内置包：`<安装目录>/resources/app/dsh/node_modules/@deepseek-ai/`
   - 用户插件目录：`<DSH_HOME>/profiles/<profile>/node_modules/<plugin>/`
     （`DSH_HOME` 默认 `~/.dsh`，桌面版 profile 通常是 `desktop`）
3. **先读官方包的 README 和注册代码再动手**，以本机版本为准：
   - `dsh-client-ui-context-menu`：菜单注册、target、resolve、icon 约定
   - `dsh-client-ui-layout`：`main` keyed slot 与 `ctx.layout.selectPanel(id)`
   - `dsh-client-ui-sidebar`：`sidebar.panellist` 入口约定
   - `dsh-client-ui-workspace`：会话/工作区快照字段、归档与置顶集合
   - `dsh-client-ui-schedule`、`dsh-client-ui-plugin-manager`：可照抄的「侧栏入口 + 全局面板」写法
4. 备份 `<DSH_HOME>/sessions`（或至少确认哪些会话可删）。真删不可恢复。

## 插件骨架

```text
<DSH_HOME>/profiles/<profile>/node_modules/dsh-session-manager/
├── package.json      # type: module；exports "./client" -> client.js；dsh.client.inject 留空
├── client.js         # window.__ModuleLoader__.load({ id, factory }) 前端 bundle
├── lib/index.js      # Host 端 ESM：export name / inject / apply
└── README.md
```

`package.json` 关键字段：

```json
{
  "name": "dsh-session-manager",
  "version": "0.1.0",
  "type": "module",
  "main": "lib/index.js",
  "exports": { ".": { "default": "./lib/index.js" }, "./client": "./client.js" },
  "dsh": { "client": { "platform": "web", "inject": [] } }
}
```
*(以上 `version` 仅为示例版本号，按实际迭代递增。)*

在 `<DSH_HOME>/profiles/<profile>/cordis.patch.yml` 的 `- insert:` 列表里加：

```yaml
- insert:
    - id: dsh-session-manager
      name: dsh-session-manager
```

改完必须**完全退出 dsh 再启动**（关窗口不算，托盘也要退出），前端 bundle 才会重新加载。

## Host 端：真正删除一个会话

`lib/index.js` 用 `ctx.inject(['webServer'], (host) => host.effect(() => host.webServer.register({...}, 'label')))`
注册本地路由 `POST /dsh-session-manager/delete`，逐会话执行：

1. 请求各 provider 停止该会话正在运行的工作（`workspaceRegistry.stopSessionActivity(sessionId)`）
2. 从 Host live 会话表摘除（`sessions.get(id)` → `liveEntryFor` → `detachEntered`），否则刷新后仍显示
3. 短延迟后先删除 `$DSH_HOME/sessions/<工作区桶>/<sessionId>/`（`rm` 带 `maxRetries`；若文件仍被锁返回 500 时保留工作区记账，避免产生不可见的僵尸目录）
4. 目录删除成功后再从工作区记账 `sessionIds`、归档集合、置顶集合移除（`detachSession` / `unarchiveSession` / `unpinSession`）
5. 删除 `$DSH_HOME/storages/session_projcache/sessions/<sessionId>.json`（缺失不算失败）

路由的安全与错误约定（沿用即可）：

- 仅本机同源：`Host` 头须为 loopback（`localhost` / `127.0.0.1` / `[::1]`）；带 `Origin` 时须与 `Host` 一致，缺少 `Origin` 时须携带自定义头 `x-dsh-session-manager: 1`，否则 403
- 会话 id 必须匹配 `^session-[A-Za-z0-9][A-Za-z0-9._-]{0,79}$`，否则 400
- 请求体上限 16 KB；非 POST 返回 405
- 会话目录和 live 记录都不存在时返回 404；删除失败返回 500
- 成功返回 `{ ok: true, sessionId, removedDirs, removedLive }`

批量删除**不需要新增批量接口**：前端串行调用单删路由即可拿到逐条进度，失败项也不会中断整批。

## 客户端扩展点速查

| 目的 | 扩展点 | 关键约定 |
| --- | --- | --- |
| 会话右键菜单 | `ctx.contextMenus.register({ id, target: "session", order, resolve })` | 目标值含 `sessionId`、`displayTitle`；动作支持 `danger`、`separatorBefore` |
| 工作区右键菜单 | 同上，`target: "workspace"` | 目标值含 `workspaceId`、`displayTitle` |
| 菜单图标 | `ctx.slots.inject("contextMenu.icon", ...)` + `register({ key }, Icon)` | 动作里写 `icon: { key }` |
| 侧栏入口 | `ctx.slots.inject("sidebar.panellist", ...)` | 注册 `{ id, order, locale, label }`，`id` 必须与面板 key 一致 |
| 全局面板 | `ctx.slots.inject("main", function* () { yield ctx.slots.register({ name: "main", key: ID, locale, inject }, Page) })` | keyed slot，`key` = 侧栏入口的 `id` |
| 从代码打开面板 | `ctx.layout.selectPanel(ID)` | `layout` 要在顶层 `inject` 里声明 |
| 浮层对话框 | `ctx.slots.inject("shell.overlay", ...)` | 列表 slot，用 portal 到 `document.body` |

前端 bundle 形态（必须与官方保持一致）：

```js
window.__ModuleLoader__.load({ id: "dsh-session-manager", factory: (require) => {
  const module = { exports: {} };
  const exports = module.exports;
  const react = require("react");
  const h = react.createElement;
  exports.name = "dsh-session-manager";
  exports.inject = ["slots", "locale", "sessions", "layout"];
  exports.apply = apply;
  return module.exports;
}});
```

## 批量管理面板实现步骤

1. **取数据**：`ctx.get("sessions").list.getSnapshot()` → `{ ids, byId }`；
   行字段 `{ id, title, blank, origin, running, updatedAt, cwd }`。
   `ctx.get("workspaces")` 提供 `{ items: [{ workspaceId, title, path, sessionIds }], archivedSessionIds, pinnedSessionIds }`。
2. **分组与排序**：剔除 `blank === true` 的空白「新会话」和 `origin === "subagent"` 的子会话；
   按 `workspaceId` 分组，未记账会话按 `cwd` 归组；组内先置顶、再按 `updatedAt` 倒序。
3. **筛选**：搜索（标题 / 会话 id / cwd / 工作区名与路径）、工作区下拉、全部 / 未归档 / 已归档三档。
4. **选择**：用 `Set` 保存 id；提供行级、分组头、全选当前列表；「选中全部已归档」要限定在当前工作区范围内
   并清空搜索，否则会选中看不见的行。
5. **删除**：二次确认（列出前几个会话、Esc 取消）→ 串行 `POST /delete` → 显示 `正在删除 x/y…` →
   404 视为「磁盘上已不存在」按成功计数 → 结束后汇总「已删除 n / 失败 m」。
6. **同步**：只调用 `ctx.get("sessions").refresh()` 重拉列表，不整页刷新；
   若被删列表里包含当前打开的会话（`location.href` 命中），才 `location.reload()` 重建上下文。
7. **入口**：侧栏图标打开面板；工作区右键、会话右键带 `workspaceId` 打开面板并预置筛选
   （会话右键需要先从 `workspaces.items[].sessionIds` 反查所属工作区）。

详细代码骨架见 [references/implementation.md](references/implementation.md)。

## 关键坑位

- **入口 id 必须一致**：`sidebar.panellist.id` 与 `main` 的 `key` 不同，侧栏点击会抛错并停留在原面板。
- **顶层 `inject` 决定 `ctx.get` 是否可用**：未声明的服务 `ctx.get(...)` 返回 `undefined`。
  `slots / locale / sessions / layout` 写顶层 `inject`；`contextMenus / workspaces` 用
  `ctx.inject([...], (sub) => ...)` 可选注入，避免某个服务缺失导致整个插件「未激活」。
- **可选服务可能晚于首次渲染**：用一个 presence store 记录注入完成，面板据此重建 store 并重新订阅，
  否则 `workspaces` 晚到时会一直显示无分组的平铺列表。
- **快照订阅**：`list.subscribe(fn)` 返回 disposer；`useSyncExternalStore` 的 `getSnapshot` 必须返回
  稳定对象，服务缺失时回退到模块级冻结常量，避免无限重渲染。
- **选择集合会随列表刷新收缩**：删除过程中 `knownIds` 变化要剔除已消失的 id；确认框标题的总数要固定为
  本次任务总量，否则边删边变。
- **工作区删空后筛选值要回退**：下拉框没有对应 option 会卡在空列表。
- **不要用整页 reload 代替 refresh**：reload 会重新 boot 前端（转圈、重连），观感像 dsh 重启。
- **样式注入**：内联样式无法表达 `:hover`，用 `<style id="...">` 注入带前缀的类；
  官方的 danger 菜单项悬停底色过淡时也在这里增强。
- **别破坏插件加载**：`package.json` 的 `dsh.client.inject` 留空；`require` 官方 UI 包要 try/catch，
  拿不到时退回自带图标。
- **谨慎操作数据**：只删会话目录与投影缓存，不动工作区文件；删除前先停止会话活动；
  批量删除必须有二次确认和进度反馈。

## 验证清单

```bash
node --check client.js          # 前端 bundle 语法
node --check lib/index.js       # Host 端是 ESM，必要时复制成 .mjs 再检查
```

再补一个不依赖浏览器的冒烟测试：用 stub React（`createElement/useState/useEffect/useMemo/useSyncExternalStore`）
加载 bundle、执行 `apply(fakeCtx)`，检查槽位/菜单注册成立、分组过滤结果正确、面板与确认框能渲染、文案 key 无缺失。
临时脚本放系统临时目录，验证完删除，不要提交。

真机验证（重启 dsh 后）：

1. 会话右键「删除会话」→ 确认 → 列表消失、磁盘目录不存在
2. 侧栏「会话管理」→ 勾选多个（含已归档）→ 删除 → 进度与汇总正确
3. 删除正在运行的会话 → 先停止工作再删除
4. 删除当前打开的会话 → 页面回到可用的新会话状态
5. 批量删除后工作区筛选、全选、搜索状态仍然自洽

## 交付

- 版本号 +1（`package.json`）并同步 README
- 提供可直接放入 `node_modules` 的目录和同名 zip（`client.js`、`package.json`、`README.md`、`lib/index.js`）
- 在 README 写明安装/卸载、入口、删除行为与「不可恢复」提醒

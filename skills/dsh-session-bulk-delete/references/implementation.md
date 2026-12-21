# 代码骨架（按需取用）

以下片段来自一个可运行的 dsh 插件实现，去掉了产品私有信息。复制前先用本机
`@deepseek-ai/dsh-client-ui-*` 的 README 与源码核对 API 名，不同 dsh 版本可能有差异。

## 1. Host：单会话真删除路由

```js
import { existsSync } from "node:fs";
import { readdir, rm } from "node:fs/promises";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

export const name = "dsh-session-manager";
export const inject = ["sessions", "workspaceRegistry"]; // 若目标版本服务名不同，请改用 ctx.inject 可选注入

const SESSION_ID_PATTERN = /^session-[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/;
const MAX_BODY_BYTES = 16 * 1024;
const LOOPBACK_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);
const CSRF_HEADER = "x-dsh-session-manager";

function resolveDshHome() {
  const configured = typeof process.env.DSH_HOME === "string" ? process.env.DSH_HOME.trim() : "";
  return configured ? resolve(configured) : join(homedir(), ".dsh");
}

function delay(ms) {
  return new Promise((done) => setTimeout(done, ms));
}

function sendJson(response, status, payload) {
  const body = JSON.stringify(payload);
  response.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "content-length": Buffer.byteLength(body),
  });
  response.end(body);
}

function sameOrigin(request) {
  const hostHeader = String(request.headers.host ?? "").trim().toLowerCase();
  if (hostHeader === "") return false;
  let hostname = "";
  try {
    hostname = new URL(`http://${hostHeader}`).hostname.toLowerCase();
  } catch {
    return false;
  }
  if (!LOOPBACK_HOSTS.has(hostname)) return false;

  const origin = String(request.headers.origin ?? "").trim();
  if (origin === "") {
    // 缺少 Origin 时（如本地 curl/无头请求），至少要求前端自定义头，降低跨站与误触风险
    return String(request.headers[CSRF_HEADER] ?? "") === "1";
  }
  try {
    return new URL(origin).host.toLowerCase() === hostHeader;
  } catch {
    return false;
  }
}

function hasId(collection, id) {
  if (!collection) return false;
  if (collection instanceof Set) return collection.has(id);
  return Array.isArray(collection) && collection.includes(id);
}

/** 会话目录按 cwd 分桶，逐桶探测，避免自己计算桶名。 */
async function findSessionDirs(home, sessionId) {
  const root = join(home, "sessions");
  const found = [];
  let groups;
  try {
    groups = await readdir(root, { withFileTypes: true });
  } catch {
    return found;
  }
  for (const group of groups) {
    if (!group.isDirectory()) continue;
    const dir = join(root, group.name, sessionId);
    if (existsSync(dir)) found.push(dir);
  }
  return found;
}

async function deleteSession(ctx, sessionId) {
  const home = resolveDshHome();
  const registry = ctx.get("sessions");
  const workspaces = ctx.get("workspaceRegistry");

  const dirs = await findSessionDirs(home, sessionId);
  const live = registry?.get?.(sessionId);
  if (dirs.length === 0 && live === undefined) {
    const error = new Error(`会话不存在：${sessionId}`);
    error.statusCode = 404;
    throw error;
  }

  // 1) 先停活动，避免边写边删
  try {
    await workspaces?.stopSessionActivity?.(sessionId);
  } catch { /* 记录日志，不阻断删除 */ }

  // 2) 从 live 表摘除 & 给持久化写句柄释放时间（Windows）
  if (live !== undefined) {
    try {
      const entry = registry.liveEntryFor(live);
      registry.detachEntered(entry);
    } catch { /* 同上 */ }
  }
  await delay(200);

  // 3) 先删会话目录；若文件仍被占用导致 500，保留工作区记账便于用户重试，避免生成“界面不可见但磁盘仍在”的僵尸目录
  for (const dir of dirs) {
    try {
      await rm(dir, { recursive: true, force: true, maxRetries: 6, retryDelay: 150 });
    } catch (error) {
      const failure = new Error(`删除会话目录失败（文件可能仍被占用）：${dir} —— ${error?.message ?? String(error)}`);
      failure.statusCode = 500;
      throw failure;
    }
  }

  // 4) 目录已删除后再清理工作区记账 / 归档 / 置顶与投影缓存
  for (const workspace of workspaces?.list?.() ?? []) {
    if (hasId(workspace?.sessionIds, sessionId)) {
      try { await workspace.detachSession(sessionId); } catch { /* 继续 */ }
    }
  }
  if (hasId(workspaces?.archivedSessionIds, sessionId)) {
    try { await workspaces.unarchiveSession(sessionId); } catch { /* 继续 */ }
  }
  if (hasId(workspaces?.pinnedSessionIds, sessionId)) {
    try { await workspaces.unpinSession(sessionId); } catch { /* 继续 */ }
  }
  try {
    await rm(join(home, "storages", "session_projcache", "sessions", `${sessionId}.json`), { force: true });
  } catch { /* 忽略 */ }

  return { ok: true, sessionId, removedDirs: dirs, removedLive: live !== undefined };
}

export function apply(ctx) {
  ctx.inject(["webServer"], (host) => {
    host.effect(() => {
      const disposers = [];
      const track = (disposer) => {
        if (typeof disposer === "function") disposers.push(disposer);
        return disposer;
      };

      track(host.webServer.register({
        kind: "exact",
        path: "/dsh-session-manager/delete",
        handler: async (request, response) => {
          if (request.method !== "POST") {
            response.writeHead(405, { allow: "POST" });
            response.end();
            return;
          }
          if (!sameOrigin(request)) {
            sendJson(response, 403, { ok: false, error: "仅允许同源请求" });
            return;
          }
          const chunks = [];
          let size = 0;
          for await (const chunk of request) {
            size += chunk.length;
            if (size > MAX_BODY_BYTES) {
              response.once("finish", () => request.destroy());
              sendJson(response, 400, { ok: false, error: "请求体过大" });
              return;
            }
            chunks.push(chunk);
          }
          let body = {};
          try {
            const text = Buffer.concat(chunks).toString("utf8").trim();
            body = text === "" ? {} : JSON.parse(text);
          } catch (error) {
            sendJson(response, 400, { ok: false, error: `无法解析请求体：${error?.message ?? String(error)}` });
            return;
          }
          const sessionId = typeof body.sessionId === "string" ? body.sessionId.trim() : "";
          if (!SESSION_ID_PATTERN.test(sessionId)) {
            sendJson(response, 400, { ok: false, error: `会话 id 非法：${sessionId || "(空)"}` });
            return;
          }
          try {
            sendJson(response, 200, await deleteSession(ctx, sessionId));
          } catch (error) {
            sendJson(response, error?.statusCode ?? 500, { ok: false, error: error?.message ?? String(error) });
          }
        },
      }, "dsh-session-manager: delete session"));

      return () => {
        for (let index = disposers.length - 1; index >= 0; index -= 1) {
          try { disposers[index](); } catch { /* 单条失败不阻断其余 */ }
        }
      };
    }, "dsh-session-manager: http routes");
  });
}
```

## 2. 客户端：注册入口、菜单、面板

```js
const PANEL_ID = "session-manager";
const inject = ["slots", "locale", "sessions", "layout"];

function apply(ctx) {
  // 可选服务：缺失时插件仍加载
  ctx.inject?.(["contextMenus"], (sub) => {
    sub.effect(() => sub.contextMenus.register({
      id: "session.manager.delete",
      target: "session",
      order: 500,
      resolve: ({ sessionId, displayTitle }) => [{
        id: "delete",
        label: t("menu.deleteSession"),
        icon: { key: "sessionManager.delete" },
        danger: true,
        run: () => askForDelete(sessionId, displayTitle),
      }],
    }), "delete menu");
  });

  ctx.slots.inject("contextMenu.icon", function* () {
    yield ctx.slots.register({ name: "contextMenu.icon", key: "sessionManager.delete" }, TrashIcon);
  });

  // 侧栏入口
  ctx.slots.inject("sidebar.panellist", function* () {
    yield ctx.slots.register({
      name: "sidebar.panellist",
      id: PANEL_ID,
      order: 40,
      locale: NS,
      label: () => t("panel.label"),
    }, ManageIcon);
  });

  // 全局面板：key 必须等于侧栏入口 id
  ctx.slots.inject("main", function* () {
    yield ctx.slots.register({
      name: "main",
      key: PANEL_ID,
      locale: NS,
      inject: () => ({ ctx, t }),
    }, SessionManagerPage);
  });
}

function openManager(ctx, workspaceId) {
  managerRequest.set({ workspaceId: workspaceId ?? "", at: Date.now() });
  try {
    ctx.get("layout")?.selectPanel?.(PANEL_ID);
  } catch { /* 面板尚未注册 */ }
}
```

## 3. 面板数据：快照 → 分组

```js
function useSessionSnapshot(ctx) {
  const store = react.useMemo(() => ({
    subscribe(listener) {
      try {
        const list = ctx?.get?.("sessions")?.list;
        if (list && typeof list.subscribe === "function") {
          const dispose = list.subscribe(listener);
          return typeof dispose === "function" ? dispose : () => {};
        }
      } catch { /* 忽略 */ }
      return () => {};
    },
    get() {
      try {
        return ctx?.get?.("sessions")?.list?.getSnapshot?.() ?? EMPTY_SESSIONS;
      } catch {
        return EMPTY_SESSIONS;
      }
    },
  }), [ctx]);
  return useStoreValue(store); // useSyncExternalStore(subscribe, get, get)
}

function buildGroups(sessions, workspaces) {
  const byId = sessions?.byId ?? {};
  const archived = new Set(workspaces?.archivedSessionIds ?? []);
  const pinned = new Set(workspaces?.pinnedSessionIds ?? []);
  const seen = new Set();
  const groups = [];

  for (const workspace of workspaces?.items ?? []) {
    const rows = [];
    for (const id of workspace.sessionIds ?? []) {
      if (seen.has(id)) continue;
      const summary = byId[id];
      if (summary === undefined) continue;
      if (summary.blank === true || summary.origin === "subagent") continue;
      seen.add(id);
      rows.push({
        id,
        title: summary.title?.trim() ?? "",
        cwd: summary.cwd ?? "",
        updatedAt: summary.updatedAt,
        archived: archived.has(id),
        pinned: pinned.has(id),
        running: summary.running === true,
      });
    }
    if (rows.length > 0) {
      groups.push({
        key: workspace.workspaceId,
        title: workspace.title || basename(workspace.path),
        path: workspace.path,
        rows: sortRows(rows),
      });
    }
  }
  // 未记账会话：按 cwd 归组
  return groups;
}

function sortRows(rows) {
  return rows.slice().sort((left, right) => {
    if (left.pinned !== right.pinned) return left.pinned ? -1 : 1;
    const leftRank = Date.parse(left.updatedAt) || 0;
    const rightRank = Date.parse(right.updatedAt) || 0;
    return rightRank - leftRank;
  });
}
```

## 4. 批量删除：串行 + 进度 + 部分失败

```js
async function deleteOne(sessionId) {
  const response = await fetch(new URL("/dsh-session-manager/delete", location.origin), {
    method: "POST",
    credentials: "same-origin",
    headers: { "content-type": "application/json", "x-dsh-session-manager": "1" },
    body: JSON.stringify({ sessionId }),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok || payload?.ok === false) {
    const failure = new Error(payload?.error || `HTTP ${response.status}`);
    failure.status = response.status;
    throw failure;
  }
  return payload;
}

async function confirmDelete(ctx, ids, t, setProgress, setNotice) {
  const failed = [];
  const deletedIds = [];
  for (let index = 0; index < ids.length; index += 1) {
    setProgress({ done: index, total: ids.length });
    try {
      await deleteOne(ids[index]);
      deletedIds.push(ids[index]);
    } catch (error) {
      if (error?.status === 404) deletedIds.push(ids[index]); // 磁盘上已不存在
      else failed.push(error.message);
    }
  }
  setProgress(null);
  try { await ctx.get("sessions")?.refresh?.(); } catch { /* 忽略 */ }
  if (failed.length === 0) setNotice({ kind: "ok", text: t("notice.deleted", { count: deletedIds.length }) });
  else setNotice({ kind: "warn", text: t("notice.partial", { done: deletedIds.length, failed: failed.length }) });

  // 仅当“当前打开的会话”确实删除成功时才整页刷新重建上下文
  if (deletedIds.some((id) => window.location.href.includes(id))) window.location.reload();
}
```

## 5. 可选服务晚到的处理

```js
const runtime = { workspaces: null };
const workspacePresence = createStore(false);

ctx.inject?.(["workspaces"], (sub) => {
  runtime.workspaces = sub.workspaces;
  workspacePresence.set(true);
  sub.effect(() => () => {
    runtime.workspaces = null;
    workspacePresence.set(false);
  }, "workspaces presence");
});

function useWorkspaceSnapshot() {
  const available = useStoreValue(workspacePresence);
  const store = react.useMemo(() => ({
    subscribe(listener) {
      const list = runtime.workspaces?.list;
      return list?.subscribe?.(listener) ?? (() => {});
    },
    get() {
      return runtime.workspaces?.list?.getSnapshot?.() ?? EMPTY_WORKSPACES;
    },
  }), [available]); // presence 变化 → 重建 store → 重新订阅
  return useStoreValue(store);
}
```

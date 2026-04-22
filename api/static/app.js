(function () {
  const React = window.React;
  const ReactDOM = window.ReactDOM;
  const htm = window.htm;
  const html = htm.bind(React.createElement);

  function useHashRoute() {
    const [hash, setHash] = React.useState(window.location.hash || "#/");
    React.useEffect(() => {
      const onChange = () => setHash(window.location.hash || "#/");
      window.addEventListener("hashchange", onChange);
      return () => window.removeEventListener("hashchange", onChange);
    }, []);
    return hash;
  }

  function useToast() {
    const [toast, setToast] = React.useState(null);
    const show = React.useCallback((msg) => {
      setToast(msg);
      setTimeout(() => setToast(null), 2500);
    }, []);
    const el = toast ? html`<div className="toast">${toast}</div>` : null;
    return { show, el };
  }

  async function apiGet(path) {
    const resp = await fetch(path);
    const text = await resp.text();
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
    if (!resp.ok) {
      throw new Error(data.detail || "请求失败");
    }
    return data;
  }

  async function apiSend(path, method, body) {
    const resp = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    const text = await resp.text();
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
    if (!resp.ok) {
      throw new Error(data.detail || "请求失败");
    }
    return data;
  }

  function Header({ route }) {
    const isSettings = route.startsWith("#/settings");
    return html`
      <div className="header">
        <div className="header-inner">
          <div className="brand">
            <div className="logo"></div>
            <div className="title">直播监控控制台</div>
          </div>
          <div className="nav">
            <a className=${!isSettings ? "active" : ""} href="#/">控制台</a>
            <a className=${isSettings ? "active" : ""} href="#/settings">通知与 Webhook 设置</a>
          </div>
        </div>
      </div>
    `;
  }

  function Switch({ on, onToggle }) {
    return html`<div className=${"switch " + (on ? "on" : "")} onClick=${onToggle} role="switch"></div>`;
  }

  function StatusBadge({ status }) {
    const label = status === "live" ? "直播中" : status === "offline" ? "未开播" : "未知";
    const dot = status === "live" ? "live" : status === "offline" ? "offline" : "unknown";
    return html`<span className="badge"><span className=${"dot " + dot}></span>${label}</span>`;
  }

  function formatTime(value) {
    if (!value) return "-";
    if (typeof value !== "string") return String(value);
    if (!value.includes("T")) return value;
    return value.replace("T", " ").replace(/\.\d+/, "").replace(/\+00:00$/, "");
  }

  function Modal({ title, children, onClose }) {
    return html`
      <div className="modal-backdrop" onClick=${(e) => e.target === e.currentTarget && onClose()}>
        <div className="modal">
          <div className="modal-header">
            <div className="modal-title">${title}</div>
            <button className="btn" onClick=${onClose}>关闭</button>
          </div>
          <div className="modal-body">${children}</div>
        </div>
      </div>
    `;
  }

  function DashboardPage({ toast }) {
    const [rooms, setRooms] = React.useState([]);
    const [events, setEvents] = React.useState([]);
    const [loading, setLoading] = React.useState(false);
    const [showAdd, setShowAdd] = React.useState(false);
    const [addInput, setAddInput] = React.useState("");
    const [addTitle, setAddTitle] = React.useState("");
    const [historyRoom, setHistoryRoom] = React.useState(null);
    const [historyEvents, setHistoryEvents] = React.useState([]);

    const refresh = React.useCallback(async () => {
      const [r, e] = await Promise.all([apiGet("/api/rooms"), apiGet("/api/events?limit=50")]);
      setRooms(r);
      setEvents(e.events || []);
    }, []);

    React.useEffect(() => {
      refresh();
      const t = setInterval(refresh, 4000);
      return () => clearInterval(t);
    }, [refresh]);

    const enabledCount = rooms.filter((x) => x.enabled).length;
    const allEnabled = rooms.length > 0 && enabledCount === rooms.length;

    async function toggleAll(next) {
      setLoading(true);
      try {
        await apiSend("/api/rooms/toggle-all", "POST", { enabled: next });
        await refresh();
        toast.show(next ? "已全部启用" : "已全部停用");
      } catch (e) {
        toast.show(e.message || "操作失败");
      } finally {
        setLoading(false);
      }
    }

    async function toggleRoom(id, next) {
      try {
        await apiSend(`/api/rooms/${id}/toggle`, "POST", { enabled: next });
        setRooms((prev) => prev.map((r) => (r.id === id ? { ...r, enabled: next } : r)));
      } catch (e) {
        toast.show(e.message || "操作失败");
      }
    }

    async function removeRoom(id) {
      if (!confirm("确认删除该直播间？")) return;
      try {
        await apiSend(`/api/rooms/${id}`, "DELETE");
        await refresh();
        toast.show("已删除");
      } catch (e) {
        toast.show(e.message || "删除失败");
      }
    }

    async function addRoom() {
      setLoading(true);
      try {
        await apiSend("/api/rooms", "POST", { input: addInput, title: addTitle || null, enabled: true });
        setShowAdd(false);
        setAddInput("");
        setAddTitle("");
        await refresh();
        toast.show("已添加");
      } catch (e) {
        toast.show(e.message || "添加失败");
      } finally {
        setLoading(false);
      }
    }

    async function openHistory(room) {
      try {
        const r = await apiGet(`/api/rooms/${room.id}/events?limit=100`);
        setHistoryRoom(room);
        setHistoryEvents(r.events || []);
      } catch (e) {
        toast.show(e.message || "加载历史失败");
      }
    }

    return html`
      <div className="container">
        <div className="grid">
          <div className="card">
            <div className="card-header">
              <div className="card-title">直播间列表</div>
              <div className="toolbar">
                <button className="btn primary" onClick=${() => setShowAdd(true)} disabled=${loading}>添加直播间</button>
                <button className="btn" onClick=${() => toggleAll(!allEnabled)} disabled=${loading || rooms.length === 0}>
                  ${allEnabled ? "全部停用" : "全部启用"}
                </button>
                <span className="muted">已启用 ${enabledCount}/${rooms.length}</span>
              </div>
            </div>
            <div className="card-body">
              ${rooms.length === 0
                ? html`<div className="muted">粘贴分享链接添加第一个直播间</div>`
                : html`
                    <table className="table">
                      <thead>
                        <tr>
                          <th>直播间</th>
                          <th>状态</th>
                          <th>最近检测</th>
                          <th>开关</th>
                          <th></th>
                        </tr>
                      </thead>
                      <tbody>
                        ${rooms.map(
                          (r) => html`
                            <tr key=${r.id}>
                              <td>
                                <div style=${{ display: "flex", alignItems: "center", gap: "10px" }}>
                                  <div className="avatar">
                                    ${r.avatarUrl
                                      ? html`<img src=${r.avatarUrl} alt="" style=${{
                                          width: "100%",
                                          height: "100%",
                                          objectFit: "cover",
                                        }} />`
                                      : html`<span>${(r.title || r.roomKey || "?").slice(0, 1)}</span>`}
                                  </div>
                                  <div>
                                    <div style=${{ fontWeight: 800, fontSize: "13px" }}>${r.title || r.roomKey}</div>
                                    <div className="muted" style=${{ fontSize: "12px" }}>${r.roomKey}</div>
                                  </div>
                                </div>
                              </td>
                              <td>${html`<${StatusBadge} status=${r.status} />`}</td>
                              <td className="muted">${formatTime(r.lastCheckedAt)}</td>
                              <td>
                                ${html`<${Switch} on=${r.enabled} onToggle=${() => toggleRoom(r.id, !r.enabled)} />`}
                              </td>
                              <td style=${{ textAlign: "right" }}>
                                <button className="btn" onClick=${() => openHistory(r)}>历史</button>
                                <button className="btn danger" onClick=${() => removeRoom(r.id)}>删除</button>
                              </td>
                            </tr>
                          `
                        )}
                      </tbody>
                    </table>
                  `}
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div className="card-title">事件与通知预览</div>
              <div className="muted">最近 50 条</div>
            </div>
            <div className="card-body">
              ${events.length === 0
                ? html`<div className="muted">暂无事件</div>`
                : html`
                    <div style=${{ display: "flex", flexDirection: "column", gap: "10px" }}>
                      ${events.map((ev) => {
                        const title = ev.type === "live_start" ? "开播" : "下播";
                        const payload = ev.payload || {};
                        const display = payload.roomTitle || payload.anchorName || payload.roomKey || ev.roomId;
                        const ds = (ev.deliveries || []).map((d) => `${d.channel}:${d.ok ? "通知成功" : "通知失败"}`).join(" · ");
                        return html`
                          <div
                            key=${ev.id}
                            style=${{
                              border: "1px solid var(--border)",
                              borderRadius: "14px",
                              padding: "10px 12px",
                              background: "rgba(15, 23, 42, 0.02)",
                            }}
                          >
                            <div style=${{ display: "flex", justifyContent: "space-between", gap: "10px" }}>
                              <div style=${{ fontWeight: 800, fontSize: "13px" }}>${title} · ${display}</div>
                              <div className="muted" style=${{ fontSize: "12px" }}>${formatTime(ev.occurredAt)}</div>
                            </div>
                            <div className="muted" style=${{ marginTop: "6px", fontSize: "12px" }}>
                              ${ds || "未通知"}
                            </div>
                          </div>
                        `;
                      })}
                    </div>
                  `}
            </div>
          </div>
        </div>

        ${showAdd
          ? html`
              <${Modal} title="添加直播间" onClose=${() => setShowAdd(false)}>
                <div style=${{ display: "flex", flexDirection: "column", gap: "10px" }}>
                  <div className="muted">支持粘贴分享文案、短链、主播主页或直播间链接</div>
                  <input
                    className="input"
                    placeholder="粘贴抖音分享链接/文案"
                    value=${addInput}
                    onInput=${(e) => setAddInput(e.target.value)}
                  />
                  <div className="row">
                    <input
                      className="input"
                      placeholder="自定义名称（可选）"
                      value=${addTitle}
                      onInput=${(e) => setAddTitle(e.target.value)}
                    />
                    <button className="btn primary" onClick=${addRoom} disabled=${loading || !addInput.trim()}>
                      确认添加
                    </button>
                  </div>
                </div>
              </${Modal}>
            `
          : null}

        ${historyRoom
          ? html`
              <${Modal} title=${`历史事件 · ${historyRoom.title || historyRoom.roomKey}`} onClose=${() => setHistoryRoom(null)}>
                ${historyEvents.length === 0
                  ? html`<div className="muted">暂无历史事件</div>`
                  : html`
                      <div style=${{ display: "flex", flexDirection: "column", gap: "10px", maxHeight: "60vh", overflow: "auto" }}>
                        ${historyEvents.map((ev) => {
                          const title = ev.type === "live_start" ? "开播" : "下播";
                          const ds = (ev.deliveries || [])
                            .map((d) => `${d.channel}:${d.ok ? "通知成功" : "通知失败"}`)
                            .join(" · ");
                          return html`
                            <div key=${ev.id} style=${{
                              border: "1px solid var(--border)",
                              borderRadius: "12px",
                              padding: "10px 12px",
                              background: "rgba(15, 23, 42, 0.02)",
                            }}>
                              <div style=${{ display: "flex", justifyContent: "space-between", gap: "10px" }}>
                                <div style=${{ fontWeight: 800, fontSize: "13px" }}>${title}</div>
                                <div className="muted" style=${{ fontSize: "12px" }}>${formatTime(ev.occurredAt)}</div>
                              </div>
                              <div className="muted" style=${{ marginTop: "6px", fontSize: "12px" }}>${ds || "未投递"}</div>
                            </div>
                          `;
                        })}
                      </div>
                    `}
              </${Modal}>
            `
          : null}
      </div>
    `;
  }

  function SettingsPage({ toast }) {
    const [settings, setSettings] = React.useState(null);
    const [saving, setSaving] = React.useState(false);
    const [testing, setTesting] = React.useState(false);

    const refresh = React.useCallback(async () => {
      const s = await apiGet("/api/settings");
      setSettings(s);
    }, []);

    React.useEffect(() => {
      refresh();
    }, [refresh]);

    if (!settings) {
      return html`<div className="container"><div className="muted">加载中...</div></div>`;
    }

    async function save() {
      setSaving(true);
      try {
        await apiSend("/api/settings", "PUT", settings);
        toast.show("已保存");
      } catch (e) {
        toast.show(e.message || "保存失败");
      } finally {
        setSaving(false);
      }
    }

    async function testWecom() {
      setTesting(true);
      try {
        const r = await apiSend("/api/settings/test-wecom", "POST");
        toast.show(r.ok ? "测试消息已发送" : `发送失败：${r.message}`);
      } catch (e) {
        toast.show(e.message || "发送失败");
      } finally {
        setTesting(false);
      }
    }

    const rule = settings.notificationRule || { onLiveStart: true, onLiveEnd: true };
    const wecom = settings.wecom || { enabled: false, webhookUrl: "" };

    return html`
      <div className="container">
        <div className="card" style=${{ maxWidth: "920px", margin: "0 auto" }}>
          <div className="card-header">
            <div className="card-title">通知与 Webhook 设置</div>
            <div className="toolbar">
              <button className="btn primary" onClick=${save} disabled=${saving}>保存设置</button>
            </div>
          </div>
          <div className="card-body" style=${{ display: "flex", flexDirection: "column", gap: "14px" }}>
            <div className="card">
              <div className="card-header">
                <div className="card-title">企业微信通知</div>
                ${html`<${Switch} on=${!!wecom.enabled} onToggle=${() =>
                  setSettings((p) => ({ ...p, wecom: { ...wecom, enabled: !wecom.enabled } }))} />`}
              </div>
              <div className="card-body" style=${{ display: "flex", flexDirection: "column", gap: "10px" }}>
                <input
                  className="input"
                  placeholder="企业微信群机器人 Webhook URL"
                  value=${wecom.webhookUrl || ""}
                  onInput=${(e) =>
                    setSettings((p) => ({ ...p, wecom: { ...wecom, webhookUrl: e.target.value } }))}
                />
                <div className="toolbar">
                  <button className="btn" onClick=${testWecom} disabled=${testing}>发送测试消息</button>
                  <span className="muted">测试消息仅用于验证可达性</span>
                </div>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <div className="card-title">触发规则</div>
              </div>
              <div className="card-body" style=${{ display: "flex", flexDirection: "column", gap: "10px" }}>
                <label style=${{ display: "flex", alignItems: "center", gap: "10px" }}>
                  <input
                    type="checkbox"
                    checked=${!!rule.onLiveStart}
                    onChange=${(e) =>
                      setSettings((p) => ({
                        ...p,
                        notificationRule: { ...rule, onLiveStart: e.target.checked },
                      }))}
                  />
                  <span>开播通知</span>
                </label>
                <label style=${{ display: "flex", alignItems: "center", gap: "10px" }}>
                  <input
                    type="checkbox"
                    checked=${!!rule.onLiveEnd}
                    onChange=${(e) =>
                      setSettings((p) => ({
                        ...p,
                        notificationRule: { ...rule, onLiveEnd: e.target.checked },
                      }))}
                  />
                  <span>下播通知</span>
                </label>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  function App() {
    const route = useHashRoute();
    const toast = useToast();
    return html`
      <div>
        <${Header} route=${route} />
        ${route.startsWith("#/settings") ? html`<${SettingsPage} toast=${toast} />` : html`<${DashboardPage} toast=${toast} />`}
        ${toast.el}
      </div>
    `;
  }

  ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} />`);
})();

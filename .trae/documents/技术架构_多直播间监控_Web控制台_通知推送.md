## 1.Architecture design

```mermaid
graph TD
  A["User Browser"] --> B["React Frontend Application"]
  B --> C["Control API Service"]
  C --> D["Monitor Orchestrator"]
  D --> E["Existing Monitor Core (Unchanged)"]
  C --> F["Config Storage (Local File)"]
  C --> G["Event Log Storage (Local File)"]
  C --> H["WeCom Bot Webhook"]
  C --> I["Custom Webhook Endpoint"]

  subgraph "Frontend Layer"
    B
  end

  subgraph "Backend Layer"
    C
    D
  end

  subgraph "Local Storage"
    F
    G
  end

  subgraph "External Services"
    H
    I
  end
```

## 2.Technology Description

* Frontend: React\@18 + TypeScript + Vite + TailwindCSS\@3

* Backend: Node.js + Express\@4（仅用于配置/开关/通知发送/状态聚合；不改动现有监控核心）

* Storage: 本地 JSON 文件（配置与事件日志），由后端读写

## 3.Route definitions

| Route     | Purpose                                   |
| --------- | ----------------------------------------- |
| /         | Web 控制台首页：直播间列表、状态、监控开关、事件预览、添加直播间入口      |
| /settings | 通知与 Webhook 设置：企微与通用 Webhook 配置、触发规则、测试发送 |

## 4.API definitions (If it includes backend services)

### 4.1 Shared TypeScript Types

```ts
export type RoomStatus = "unknown" | "offline" | "live";

export type MonitorRoom = {
  id: string;              // internal id
  title?: string;          // display name (optional)
  source: "share_link";   // current scope: parse from share link
  sourceValue: string;     // the original share link
  parsed: {
    roomKey: string;       // identifier required by existing monitor core
  };
  enabled: boolean;        // monitoring toggle
  status: RoomStatus;
  lastCheckedAt?: string;  // ISO time
  lastStatusAt?: string;   // ISO time
  createdAt: string;       // ISO time
};

export type NotificationRule = {
  onLiveStart: boolean;
  onLiveEnd: boolean;
};

export type WecomConfig = {
  enabled: boolean;
  webhookUrl: string;      // WeCom group bot webhook
};

export type CustomWebhookConfig = {
  enabled: boolean;
  url: string;
  method: "POST";
  headers?: Record<string, string>;
};

export type AppSettings = {
  notificationRule: NotificationRule;
  wecom: WecomConfig;
  customWebhook: CustomWebhookConfig;
};

export type MonitorEvent = {
  id: string;
  type: "live_start" | "live_end";
  roomId: string;
  occurredAt: string; // ISO time
  payload?: Record<string, unknown>;
  deliveries: Array<{
    channel: "wecom" | "custom_webhook";
    ok: boolean;
    message?: string;
    sentAt: string;
  }>;
};
```

### 4.2 Core API

1. Parse share link

```
POST /api/rooms/parse-share-link
```

Request:

| Param Name | Param Type | isRequired | Description |
| ---------- | ---------- | ---------- | ----------- |
| url        | string     | true       | 直播分享链接      |

Response:

| Param Name | Param Type | Description       |
| ---------- | ---------- | ----------------- |
| roomKey    | string     | 可交给“监控核心”使用的直播间标识 |

1. Rooms CRUD & toggle

```
GET /api/rooms
POST /api/rooms
PATCH /api/rooms/:id
DELETE /api/rooms/:id
POST /api/rooms/:id/toggle
POST /api/rooms/toggle-all
```

说明：

* POST /api/rooms：创建直播间（需包含 sourceValue 与 parsed.roomKey）

* toggle 接口仅更新 enabled，不触碰监控核心内部实现

1. Settings

```
GET /api/settings
PUT /api/settings
POST /api/settings/test-wecom
POST /api/settings/test-webhook
```

1. Events

```
GET /api/events?limit=50
```

### 4.3 Key Backend Responsibilities (Boundaries)

* **不改监控核心**：Existing Monitor Core 作为黑盒模块/进程使用；新增的 Monitor Orchestrator 只负责“按直播间维度启动/停止/调度”和“汇总状态”。

* **多直播间并行**：Orchestrator 根据 rooms.enabled 维护多个监控任务；可限制并发与间隔（例如按轮询间隔统一调度）以避免资源占用过高。

* **通知发送解耦**：事件生成后进入统一的 delivery 流程；分别向 WeCom webhook 与 custom webhook 投递，并记录成功/失败到事件日志。

## 5.Server architecture diagram (If it includes backend services)

```mermaid
graph TD
  A["Client / Frontend"] --> B["API Controller"]
  B --> C["Room Service"]
  B --> D["Settings Service"]
  B --> E["Event Service"]
  C --> F["Monitor Orchestrator"]
  F --> G["Existing Monitor Core (Unchanged)"]
  C --> H["Config File Repository"]
  E --> I["Event Log Repository"]
  E --> J["Notification Delivery"]
  J --> K["WeCom Bot Webhook"]
  J --> L["Custom Webhook Endpoint"]

  subgraph "Server"
    B
    C
    D
    E
    F
    J
    H
    I
  end
```


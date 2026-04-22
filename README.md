# 独立运行的抖音直播监控工具

## 文件说明
- `douyin_stream_monitor.py`: 主脚本，用于监控抖音主播是否开播。
- `src/`: 包含脚本运行所需的依赖模块。
- `api/`: Web 控制台与后端 API（多直播间监控编排、企微通知、配置存储）。
- `data/app_state.json`: Web 控制台运行时的本地持久化数据（自动生成）。
- `requirements.txt`: 列出了运行脚本所需的 Python 库。

## 使用方法
### 方式 A：Web 控制台（推荐，支持多直播间/开关/企微通知）
1. 安装依赖：
   ```bash
   pip install -r requirements.txt
   ```
2. 启动服务：
   ```bash
   python -m uvicorn api.app:app --host 0.0.0.0 --port 8000
   ```
3. 浏览器打开：
   - 本机：`http://127.0.0.1:8000/`
   - 服务器：`http://<服务器IP>:8000/`

4. 在“通知与 Webhook 设置”里配置企业微信机器人 Webhook：
   - 启用开关
   - 填入 Webhook URL
   - 点击“发送测试消息”验证可达

5. 回到“控制台”页：
   - 点击“添加直播间”，粘贴抖音分享文案/短链/主页/直播间链接
   - 开启单个直播间监控开关或“一键全部启用”
   - 系统会在检测到开播/下播时推送企业微信通知

### 方式 B：命令行单直播间（历史用法）
1. 确保已安装 Python 3.11 或更高版本。
2. 安装依赖库：
   ```bash
   pip install -r requirements.txt
   ```
3. 运行脚本：
   ```bash
   python douyin_stream_monitor.py
   ```
4. 输入抖音直播间链接，检查主播是否开播。

## 注意事项
- 请确保网络连接正常，以便脚本能够访问抖音直播间数据。
- 如果需要代理，请在代码中配置代理地址。

## 服务器部署建议
### Systemd（Linux）
1. 将项目放到服务器目录，例如 `/opt/douyinMonitor`，并用虚拟环境安装依赖。
2. 创建服务文件（示例）：
   - ExecStart：`/opt/douyinMonitor/.venv/bin/python -m uvicorn api.app:app --host 0.0.0.0 --port 8000`
3. 建议用 Nginx 反代到 8000，并用防火墙限制访问来源。

## 数据与安全
- 企业微信 Webhook URL 属于敏感配置，请勿公开分享。
- Web 控制台的配置与事件记录存储在 `data/app_state.json`，你可以定期备份该文件。


------------------部署-------------------
太好了，你已经有腾讯云服务器了。下面我按**Ubuntu 22.04（最常见）**给你一套可直接执行的部署流程。  
你的项目是 FastAPI + 静态页面，所以部署很顺。

**默认假设**
- 系统：Ubuntu 22.04
- 项目目录：`/opt/douyinMonitor`
- 服务端口：`8000`（内部）
- 对外访问：Nginx 反代到 80/443

---

**一键思路**
- 代码放服务器
- Python 虚拟环境安装依赖
- 用 `systemd` 托管 `uvicorn`
- 用 Nginx 暴露公网
- 配安全组与防火墙
- 浏览器访问并配置企微 Webhook

---

**1) 连接服务器并准备环境**

```bash
ssh root@你的服务器公网IP
apt update && apt upgrade -y
apt install -y python3 python3-venv python3-pip nginx git
```

---

**2) 上传项目代码**

如果你有 Git 仓库：

```bash
cd /opt
git clone 你的仓库地址 douyinMonitor
cd /opt/douyinMonitor
```

如果你本地是文件夹（Windows），可以用 `scp`/`WinSCP` 上传到 `/opt/douyinMonitor`。

---

**3) 安装 Python 依赖**

```bash
cd /opt/douyinMonitor
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

---

**4) 先手动启动测试**

```bash
cd /opt/douyinMonitor
source .venv/bin/activate
python -m uvicorn api.app:app --host 0.0.0.0 --port 8000
```

浏览器打开：`http://服务器IP:8000/`  
能打开控制台就说明应用正常。然后 `Ctrl+C` 停掉。

---

**5) 配置 systemd（开机自启）**

创建服务文件：

```bash
cat >/etc/systemd/system/douyin-monitor.service <<'EOF'
[Unit]
Description=Douyin Monitor FastAPI Service
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/douyinMonitor
ExecStart=/opt/douyinMonitor/.venv/bin/python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3
User=root
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
```

启动并设为开机自启：

```bash
systemctl daemon-reload
systemctl enable douyin-monitor
systemctl start douyin-monitor
systemctl status douyin-monitor --no-pager
```

看日志：

```bash
journalctl -u douyin-monitor -f
```

---

**6) 配置 Nginx 反向代理**

```bash
cat >/etc/nginx/sites-available/douyin-monitor <<'EOF'
server {
    listen 80;
    server_name _;
    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
EOF

ln -sf /etc/nginx/sites-available/douyin-monitor /etc/nginx/sites-enabled/douyin-monitor
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl restart nginx
```

现在可直接访问：`http://服务器IP/`

---

**7) 腾讯云必须放行端口**

到腾讯云控制台 -> 安全组，放行：
- `22`（SSH）
- `80`（HTTP）
- `443`（HTTPS，后续上证书）

如果服务器启用了 UFW，再执行：

```bash
ufw allow 22
ufw allow 80
ufw allow 443
ufw status
```

---

**8) 上线后首次配置（网页里）**

打开你的控制台后：
- 添加直播间（可贴分享文案/短链）
- 打开监控开关（单个或全部）
- 进入“通知与 Webhook 设置”
- 填入企业微信机器人 Webhook
- 点击“发送测试消息”
- 验证开播/下播通知

---

**9)（可选）绑定域名 + HTTPS**

如果你有域名，先把 A 记录指向服务器 IP，然后：

```bash
apt install -y certbot python3-certbot-nginx
certbot --nginx -d 你的域名
```

---

**10) 以后更新代码的流程**

```bash
cd /opt/douyinMonitor
git pull
source .venv/bin/activate
pip install -r requirements.txt
systemctl restart douyin-monitor
systemctl status douyin-monitor --no-pager
```

---

如果你愿意，我下一条可以直接给你一份**按你的实际信息填好的命令版本**（IP、域名、项目路径都替换好），你只要复制执行就行。
# GreenCloud SSDKVM-1 日本东京（软银）补货监控

零 AI 额度消耗（**0% Antigravity 周额度**），关机也能 24 小时运行的 GitHub Actions + Python 定时监控脚本。

## 工作原理

- 监控直链：`https://greencloudvps.com/billing/store/ssd-kvm-vps/kvmjp-1-softbank`
- **不跟随 302 跳转**：经实测，GreenCloud WHMCS 商店在**有货**时会返回 `HTTP 302` 跳转到 `cart.php?a=confproduct`；**缺货**时会返回 `HTTP 200` 并在页面中包含 `Out of Stock`。
- **通知规则**：
  - **已补货**：立即发邮件（只要仍有货，每次运行都会发，防止漏看）。
  - **检测异常**：自动重试 1 次后仍失败，发异常报警邮件。
  - **每天 09:00（北京时间 / `01:00 UTC`）**：发送 1 封日报，确认监控仍在正常运行。
  - **其余缺货时段**：静默退出，不发邮件不打扰。

## 额度与仓库可见性说明

- 代码里**没有任何密码或邮箱**（全部放在 GitHub Secrets 里），因此强烈建议建为 **Public（公开）仓库**，GitHub Actions **完全免费、不限分钟数**。
- 如果你一定要建 **Private（私有）仓库**：GitHub 免费版每月提供 `2,000` 分钟，而每次任务会按向上取整计为 `1` 分钟——每 15 分钟一次约 `2,880` 分钟/月（会超额），届时请把 `.github/workflows/monitor.yml` 中的频率改为 `*/30 * * * *`（约 `1,440` 分钟/月）。

## 快速部署步骤

### 1. 创建 GitHub 仓库并上传文件
在 GitHub 新建一个仓库（推荐 **Public**），把以下文件上传到仓库（保持目录结构）：
- `check_stock.py`
- `.github/workflows/monitor.yml`
- `README.md`

### 2. 获取发信邮箱授权码（二选一）
- **Gmail（推荐）**：开启两步验证 → 访问 Google 账号「安全」→ 搜索「应用专用密码（App passwords）」→ 生成 16 位密码。
- **QQ / 163 邮箱**：在邮箱网页版「设置 → 账户」里开启 SMTP 服务并获取授权码（同时需要多配下面的 `SMTP_HOST` / `SMTP_PORT`）。

### 3. 配置 GitHub Secrets
进入仓库 **Settings → Secrets and variables → Actions → New repository secret**，添加：

| Secret 名称 | 必填 | 说明 |
|---|---|---|
| `SMTP_USER` | 是 | 发信邮箱地址（如 `you@gmail.com`） |
| `SMTP_PASS` | 是 | Gmail 16 位应用专用密码（或 QQ/163 授权码） |
| `NOTIFY_TO` | 是 | 收件邮箱（可以是任意邮箱，如 QQ / 163 / Outlook / Gmail；多个邮箱用逗号 `,` 分隔） |
| `SMTP_HOST` | 否 | 默认 `smtp.gmail.com`（QQ 填 `smtp.qq.com`，163 填 `smtp.163.com`） |
| `SMTP_PORT` | 否 | 默认 `465`（SSL） |

### 4. 手动测试发信
进入仓库 **Actions** 页面 → 选中 **GreenCloud SoftBank Stock Monitor** → 点击右侧 **Run workflow**（保持勾选 `send_test_email`）→ 几十秒后去收件箱确认收到【测试】邮件即可。

## 想顺便监控其他档位？
把 `monitor.yml` 里的 `TARGET_URL` 换成对应的软银直链即可：
- SSDKVM-1（$6/月）：`https://greencloudvps.com/billing/store/ssd-kvm-vps/kvmjp-1-softbank`
- SSDKVM-2（$10/月）：`https://greencloudvps.com/billing/store/ssd-kvm-vps/kvmjp-2-softbank`
- SSDKVM-3（$20/月）：`https://greencloudvps.com/billing/store/ssd-kvm-vps/kvmjp-3-softbank`
- SSDKVM-4（$40/月）：`https://greencloudvps.com/billing/store/ssd-kvm-vps/kvmjp-4-softbank`
- SSDKVM-5（$80/月）：`https://greencloudvps.com/billing/store/ssd-kvm-vps/kvmjp-5-softbank`

# UWC CSC Winter Olympics 2026 - Tournament Management System

## 📋 Project Overview

UWC CSC Winter Olympics 2026 is a dedicated tournament management system designed for the annual sports festival at UWC Changshu China. This is the **third generation** of the system, built upon the successful operation of the previous two years with comprehensive optimizations and enhanced features. The system supports complete knockout tournament management, real-time score updates, and automatic point calculation.

## 🏗️ System Architecture

- **Backend Framework**: Flask (Python) with Flask-SQLAlchemy
- **Database**: MySQL (via PyMySQL)
- **Frontend**: HTML/CSS/html/JavaScript (Responsive Design)
- **Deployment**: Local execution, LAN access, Public access via tunneling

Project files are grouped by purpose: Python modules in `backend/`, page templates in
`frontend/`, static files in `assets/`, sports rulebooks in `rulebook/`, and the MySQL
schema in `database/schema_mysql.sql`.

## ✨ Core Features

### 1. Event Management

- Create/Edit/Delete tournament events
- Multi-round knockout tournament support:
  - **Round 1**: Quarter Finals (6 matches)
  - **Round 2**: Semi Finals (3 matches)
  - **Round 3**: Round Robin Finals (3 matches)
- Automatic bracket generation

### 2. Scoring System

- Real-time score upload
- Automatic winner determination and advancement
- Tie prevention validation
- Live winner display

### 3. Points System (**3rd Generation Improvement**)

- **Competition Points**: Automatically calculated based on rankings
  - Individual: 25/20/15
  - Team: 50/45/40
  - House: 75/65/55
- **Participation Points**: Manually adjustable (New in 3rd Gen)
- **Total Points** = Competition Points + Participation Points
- **Anti-tampering**: Points automatically deducted when matches are deleted

### 4. House Rankings

- Real-time ranking updates
- Visual progress bars
- Detailed points breakdown display
- Final-day results hiding mechanism

### 5. Time Control (**3rd Generation Improvement**)

- Automatic match status updates (scheduled tasks)
- Configurable final-day results release time
- Automatic ranking hiding before release

### 6. Admin Dashboard

- Key-protected access
- House points management
- Player management (optional)
- Release time configuration

## 🚀 Improvements from Previous Generations

### First Generation (2024)

- SQLite database
- Basic knockout tournament
- Manual point management

### Second Generation (2025)

- Migrated to MongoDB
- Introduced automatic advancement
- Basic point calculation

### Third Generation (2026) - **Current Version**

- ✅ **Dual Points System**: Competition + Participation points
- ✅ **Anti-tampering**: Automatic point deduction on match deletion
- ✅ **Automatic Time Control**: Scheduled match status updates
- ✅ **Round Robin Finals**: Each finalist plays every other
- ✅ **Live Winner Display**: Instant winner determination
- ✅ **LAN Access**: Direct access within campus network
- ✅ **Mobile Optimization**: Responsive design for phones

## 📦 Installation & Deployment

### Requirements

- Python 3.8+
- MySQL 8.0+ server
- pip package manager

### Quick Start

1. **Clone the repository**

```bash
git clone https://github.com/your-repo/csc-olympics-2026.git
cd csc-olympics-2026
```

## ⚙️ Configuration (.env)

All secrets and environment-specific settings are stored in `.env`, which is **git-ignored** and read by [`backend/config.py`](backend/config.py:1).

复制模板并填写真实值：

```bash
copy .env.example .env        # Windows
cp .env.example .env          # Linux / macOS
```

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `SECRET_KEY` | 管理后台密钥，入口为 `http://<host>/<key>/management/` | `please enter key` |
| `HOST` | 监听地址，`0.0.0.0` 允许局域网访问 | `0.0.0.0` |
| `PORT` | 监听端口，80 为默认 HTTP 端口（Windows 下可能需管理员权限） | `80` |
| `DEBUG` | 调试模式，正式比赛部署建议设为 `false` | `true` |
| `SQL_HOST` / `SQL_PORT` | MySQL 主机与端口 | `localhost` / `3306` |
| `SQL_USER` / `SQL_PASSWORD` | MySQL 账号与密码 | `root` / 空 |
| `SQL_DATABASE` / `SQL_CHARSET` | 数据库名与字符集 | `olympics2026` / `utf8mb4` |
| `DATABASE_URL` | 直接提供完整连接串（设置后忽略上面的 `SQL_*`） | 未设置 |
| `EVENT_DAY1` ~ `EVENT_DAY6` | 六天赛程日期 | `2026-11-09` ~ `2026-11-14` |
| `THIRD_DAY_RELEASE_TIME` | Final-day results default release time | `2026-11-14 20:00:00` |

自检与启动（本机开发环境为 conda 环境 `Olympics`）：

```bash
conda activate Olympics
python Testconnection.py    # 数据库连接自检，密码在输出中已脱敏
python run.py               # 启动服务
```

注意：

- `.env` 中定义的值优先于系统中同名的环境变量，避免被无关的全局变量（如某些工具设置的 `DEBUG=release`）意外覆盖。
- `DEBUG=true` 时重载器已把 `.env` 加入监听（见 [`run.py`](run.py:48)），保存 `.env` 会自动重启生效；`DEBUG=false` 时必须手动重启。
- 更换 `SECRET_KEY` 后管理后台地址随之改变（`/<新密钥>/management/`），旧链接会跳回首页。
- 容器部署时请用 `--env-file` 传入配置，不要把 `.env` 打包进镜像。

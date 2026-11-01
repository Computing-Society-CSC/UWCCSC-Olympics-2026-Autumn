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

Copy the template and enter the real values:

```bash
copy .env.example .env        # Windows
cp .env.example .env          # Linux / macOS
```

| Variable | Description | Default |
| --- | --- | --- |
| `SECRET_KEY` | Management key; access the dashboard at `http://<host>/<key>/management/` | `please enter key` |
| `HOST` | Listening address; `0.0.0.0` allows LAN access | `0.0.0.0` |
| `PORT` | Listening port; port 80 is standard HTTP and may require administrator rights on Windows | `80` |
| `DEBUG` | Debug mode; use `false` for live competition deployments | `true` |
| `SQL_HOST` / `SQL_PORT` | MySQL host and port | `localhost` / `3306` |
| `SQL_USER` / `SQL_PASSWORD` | MySQL username and password | `root` / empty |
| `SQL_DATABASE` / `SQL_CHARSET` | Database name and character set | `olympics2026` / `utf8mb4` |
| `DATABASE_URL` | Full connection string; overrides the `SQL_*` settings above | unset |
| `EVENT_DAY1` ~ `EVENT_DAY6` | Dates for the six competition days | `2026-11-09` ~ `2026-11-14` |
| `THIRD_DAY_RELEASE_TIME` | Final-day results default release time | `2026-11-14 20:00:00` |

Test and start the app (local development uses the `Olympics` conda environment):

```bash
conda activate Olympics
python Testconnection.py    # Test the database connection; output redacts the password.
python run.py               # Start the service.
```

Notes:

- Values in `.env` override same-named system variables, preventing unrelated globals such as `DEBUG=release` from taking effect.
- With `DEBUG=true`, the reloader watches `.env` (see [`run.py`](run.py:48)) and restarts after changes. Restart manually with `DEBUG=false`.
- Changing `SECRET_KEY` changes the management URL to `/<new-key>/management/`; old links return to the home page.
- For containers, pass settings with `--env-file` and do not include `.env` in the image.

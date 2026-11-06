# UWC CSC Winter Olympics 2026 - Tournament Management System

## 📋 Project Overview

UWC CSC Winter Olympics 2026 is a dedicated tournament management system designed for the annual sports festival at UWC Changshu China. This is the **third generation** of the system, built upon the successful operation of the previous two years with comprehensive optimizations and enhanced features. The system supports complete knockout tournament management, real-time score updates, and automatic point calculation.

## 🏗️ System Architecture

- **Backend Framework**: Flask (Python) with Flask-SQLAlchemy
- **Database**: MySQL (via PyMySQL)
- **Frontend**: HTML/CSS/html/JavaScript (Responsive Design)
- **Deployment**: Local execution, LAN access, Public access via tunneling

Project files are grouped by purpose: Python modules in `backend/`, page templates in
`frontend/`, static files in `assets/`, sports rulebooks in `RuleBook/` (2026 edition; older
editions are archived under `RuleBook/archive/`), and the MySQL
schema in `database/schema_mysql.sql`.

## ✨ Core Features

### 1. Event Management

- Create/Edit/Delete tournament events
- Multi-round knockout tournament support:
  - **Round 1**: Quarter Finals (6 matches)
  - **Round 2**: Semi Finals (3 matches)
  - **Round 3**: Round Robin Finals (3 matches)
- Automatic bracket generation

### 1b. Sport Formats (2026 Rulebook)

- **Track & Field**: 60m, 125m, 400m, 800m, 4×100m relay, long jump
  - 60m / 125m / 400m / 4×100m use heats + finals; 800m is a single race without finals
- **Swimming**: 50m freestyle, 50m breaststroke, and the 4×50m mixed relay
- **Football**: 12 houses → 6 → 3 → 3-house round robin · 7v7 · 15 minutes; knockout ties go to penalties; Round 3 uses win 3 / draw 1 / loss 0
- **Food Eating**: three challenge rounds, 12–1 points per round, cumulative final ranking
- **Speed Chess**: 3 boards per fixture; win 1, draw 0.5; a 1.5–1.5 fixture goes to a head-to-head tiebreak
- **Category**: Individual / Team / House is auto-selected from the sport and can still be overridden
- **Gender**: each event can be tagged Male / Female / Mixed. Create separate Male and Female events for split draws; this also drives the B3/C5 placement bonus.

Category mapping from the 2026 rulebook events list (p.4–5 colour legend):

| Category | Sports |
| --- | --- |
| Individual | Track and Field, Swimming, Tennis, Badminton, Long Jump, Table Tennis, Food Eating, Arm Wrestling, Darts, Kayaking |
| Team | Track and Field Relay, Swimming Relay, Basketball, Volleyball, Football, Frisbee, Speed Chess |
| House | Archery, Tug of War, Dodgeball |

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

### 4. House Points Breakdown

- View each house's competition and participation points
- See which event results contribute to each house's total
- Access the breakdown from the home page and site navigation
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

### First-Time Setup

1. **Clone the repository**

```bash
git clone https://github.com/Computing-Society-CSC/UWCCSC-Olympics-2026-Autumn.git
cd UWCCSC-Olympics-2026-Autumn
```

## ⚙️ Configuration (.env)

All secrets and environment-specific settings are stored in `.env`, which is **git-ignored** and read by [`backend/config.py`](backend/config.py:1). Do not commit or share this file.

A safe template is included as [`.env.example`](.env.example): copy it to `.env` and fill in the real values.

Before deployment, replace the placeholder `SECRET_KEY` in `.env` with a strong private value.

| Variable | Description | Current local setting |
| --- | --- | --- |
| `SECRET_KEY` | Management key; access the dashboard at `http://<host>/<key>/management/` | Set in `.env`; do not share it |
| `HOST` | Listening address; `0.0.0.0` allows LAN access | `0.0.0.0` |
| `PORT` | Listening port; unset locally, so the default `80` is used. Docker sets it to `5000` | unset |
| `DEBUG` | Debug mode; use `false` for live competition deployments | `true` (change before deployment) |
| `SQL_HOST` / `SQL_PORT` | MySQL host and port | `localhost` / `3306` |
| `SQL_USER` / `SQL_PASSWORD` | MySQL username and password | `root` / empty |
| `SQL_DATABASE` / `SQL_CHARSET` | Database name and character set | `olympics2026` / `utf8mb4` |
| `DATABASE_URL` | Full connection string; overrides the `SQL_*` settings above | unset |

The six competition dates, the opening time used by the home-page countdown, and the final-day
release time are **not** configured in `.env`. They are stored in the database `settings` table and
edited at `http://<host>/<key>/management/release-time/` (Day 1 + opening time + release time;
Day 2–6 are derived).

### Every Time You Run the Website

1. Start MySQL locally (or use the Docker setup). Make sure the database in `.env` exists.
2. Test the connection:

```bash
python Testconnection.py
```

3. Start the server:

```bash
python run.py
```

Continue to the last command only after the connection test prints `MySQL connection successful.` Keep the terminal window open while the website is running.

- Website: `http://127.0.0.1/`
- LAN address: printed by `run.py` when the server starts
- Management dashboard: printed by `run.py`; the URL contains the secret management key
- Stop the website: press `Control+C` in the terminal running `run.py`
- If startup reports that port 80 is already in use, another copy of the website is probably already running. Stop it with `Control+C` before starting again.

Notes:

- Values in `.env` override same-named system variables, preventing unrelated globals such as `DEBUG=release` from taking effect.
- The current `.env` uses `DEBUG=true` for development; set it to `false` before live competition deployment, then restart `run.py` manually.
- `DATABASE_URL`, when enabled, overrides all separate `SQL_*` settings.
- Changing `SECRET_KEY` changes the management URL to `/<new-key>/management/`; old links return to the home page.
- For containers, pass settings with `--env-file` and do not include `.env` in the image.

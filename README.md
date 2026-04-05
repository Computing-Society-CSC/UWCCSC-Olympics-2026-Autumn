# CSC Olympics 2026 - Tournament Management System

## 📋 Project Overview

CSC Olympics 2026 is a dedicated tournament management system designed for the annual sports festival at UWC Changshu China. This is the **third generation** of the system, built upon the successful operation of the previous two years with comprehensive optimizations and enhanced features. The system supports complete knockout tournament management, real-time score updates, and automatic point calculation.

## 🏗️ System Architecture

- **Backend Framework**: Flask (Python)
- **Database**: MongoDB (Local/Cloud support)
- **Frontend**: HTML/CSS/html/JavaScript (Responsive Design)
- **Deployment**: Local execution, LAN access, Public access via tunneling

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
- Day 3 results hiding mechanism

### 5. Time Control (**3rd Generation Improvement**)

- Automatic match status updates (scheduled tasks)
- Configurable Day 3 results release time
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
- MongoDB (Local/Atlas)
- pip package manager

### Quick Start

1. **Clone the repository**

```bash
git clone https://github.com/your-repo/csc-olympics-2026.git
cd csc-olympics-2026
```

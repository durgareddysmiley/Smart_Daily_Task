# TaskFlow – Multi-User Daily Task Management System

A beginner-friendly, secure full-stack web application built with **React.js (Vite)**, **Python Flask**, and **SQLite** (local) / **PostgreSQL** (production).

Each user can register, log in, manage their own personal tasks, and track daily/weekly progress independently.

---

## Project Structure

```text
TaskFlow/
├── backend/
│   ├── app.py             # Flask REST API routes, authentication & ownership checks
│   ├── database.py        # SQLite (local) & PostgreSQL (production) database helpers
│   ├── migrate_tasks.py   # Safe helper to assign existing legacy tasks to your account
│   ├── requirements.txt   # Python dependencies
│   ├── Procfile           # Gunicorn start command for Render
│   └── .env.example       # Backend environment variable template
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   ├── vercel.json        # SPA routing rewrite for Vercel
│   ├── .env.example       # Frontend environment variable template
│   └── src/
│       ├── config.js          # Backend API base URL (VITE_API_URL)
│       ├── pages/
│       │   ├── LoginPage.jsx      # User login page
│       │   └── RegisterPage.jsx   # User registration page
│       ├── components/
│       │   ├── Dashboard.jsx      # Summary cards, progress bars & 7-day chart
│       │   ├── Navbar.jsx         # Sidebar navigation, user name & logout button
│       │   └── TaskCard.jsx       # Task card with Complete/Edit/Delete buttons
│       ├── App.jsx                # Auth session guard, API calls, form & filters
│       ├── App.css                # Responsive styling
│       └── main.jsx               # React entry point
├── render.yaml            # Render Blueprint for backend + PostgreSQL
└── README.md
```

---

## Security & Architecture Overview

1. **Password Hashing:**
   - Passwords are never stored in plain text. [`app.py`](backend/app.py) hashes passwords using `werkzeug.security.generate_password_hash()` and verifies logins with `check_password_hash()`.
2. **Token Authentication & Logout:**
   - On login, Flask signs a token using `itsdangerous.URLSafeTimedSerializer` and `SECRET_KEY`.
   - React stores the token in `localStorage` and sends `Authorization: Bearer <token>` on every request so users stay logged in after refreshing.
   - Logging out calls `POST /auth/logout`, which saves the token in the `revoked_tokens` table so it cannot be reused.
3. **Strict Task Ownership (`user_id`):**
   - Every task belongs to a `user_id` referencing `users(id)`.
   - All task and dashboard endpoints use `@login_required`, extract `user_id` from the verified token (`g.current_user["id"]`), and verify ownership before returning, updating, completing, or deleting any task (returning `403 Forbidden` if another user attempts access).

---

## REST API Endpoints

### Authentication
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | Public | Register a new user account |
| `POST` | `/auth/login` | Public | Verify credentials and return token |
| `POST` | `/auth/logout` | Required | Revoke current token |
| `GET` | `/auth/me` | Required | Verify session & return current user |

### Tasks & Dashboard (Protected)
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/tasks` | Get all tasks belonging to the logged-in user |
| `POST` | `/tasks` | Create a new task for the logged-in user |
| `PUT` | `/tasks/<id>` | Update a task (only if owned by logged-in user) |
| `DELETE` | `/tasks/<id>` | Delete a task (only if owned by logged-in user) |
| `PATCH` | `/tasks/<id>/complete` | Mark a task `Completed` or `Pending` (only if owned by logged-in user) |
| `GET` | `/dashboard` | Get logged-in user's totals, percentages & 7-day chart |
| `GET` | `/health` | Service & database connectivity health check |

---

## Running Locally

### 1. Start the Backend (Flask + SQLite)
Open a terminal in `TaskFlow/backend`:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

Backend runs at `http://127.0.0.1:5000`.

### 2. Start the Frontend (React + Vite)
Open a second terminal in `TaskFlow/frontend`:

```powershell
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173` in your browser.

---

## Migrating Existing SQLite Tasks (Without Deleting Data)

If you already had tasks in `TaskFlow/backend/tasks.db` before upgrading to multi-user:

1. When Flask starts, [`init_db()`](backend/database.py) automatically adds the `user_id` column via `ALTER TABLE tasks ADD COLUMN user_id ...` while keeping all existing rows intact (`user_id = NULL`).
2. Start the app and **register your own account** on the Registration page.
3. Run the migration script to assign your legacy tasks to your new account:

```powershell
cd TaskFlow\backend
.\venv\Scripts\python.exe migrate_tasks.py --email your-email@example.com
```

All existing tasks will now appear on your dashboard, and no other user can see them.

---

## Testing Two Different Accounts

1. Open `http://localhost:5173` (you are redirected to `/login`).
2. Click **Register** and create **User A**, then log in and add 3 tasks.
3. Click **Logout** (redirected back to `/login`).
4. Click **Register** and create **User B**, then log in:
   - User B's dashboard shows **0 tasks** (cannot see User A's tasks).
   - User B creates 2 tasks; User B's dashboard stats reflect only those 2 tasks.
5. Log out and log back in as **User A**: User A sees only their 3 tasks.

---

## Public Deployment (Render + Neon PostgreSQL + Vercel)

### Step 1: Database (Neon PostgreSQL)
1. In your **Neon** console, copy the active PostgreSQL connection string (`postgresql://...sslmode=require`).
2. Keep this secret in `TaskFlow/backend/.env` locally (never commit `.env` to GitHub) and paste it into Render's `DATABASE_URL` environment variable.

### Step 2: Deploy Backend on Render
1. Push your repository to GitHub.
2. In **Render**, create a **Web Service** connected to your GitHub repo:
   - **Runtime:** `Python 3`
   - **Root Directory:** `TaskFlow/backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
   - **Health Check Path:** `/health`
   - **Environment Variables:**
     - `FLASK_ENV`: `production`
     - `SECRET_KEY`: generate a long random secret string
     - `DATABASE_URL`: paste your Neon PostgreSQL connection URL
     - `CORS_ORIGINS`: your Vercel frontend URL (e.g., `https://taskflow-app.vercel.app`)

### Step 2: Deploy Frontend on Vercel
1. In **Vercel**, import the same GitHub repository:
   - **Root Directory:** `TaskFlow/frontend`
   - **Framework Preset:** `Vite`
   - **Environment Variable:**
     - `VITE_API_URL`: your Render backend URL (e.g., `https://taskflow-backend.onrender.com`)
2. Deploy, then copy your Vercel URL back into Render's `CORS_ORIGINS` environment variable and redeploy Render.

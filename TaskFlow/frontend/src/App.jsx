import React, { useEffect, useState } from "react";
import { API_URL } from "./config.js";
import Navbar from "./components/Navbar.jsx";
import Dashboard from "./components/Dashboard.jsx";
import TaskCard from "./components/TaskCard.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";

const TOKEN_STORAGE_KEY = "taskflow_token";

function getTodayDate() {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

const DEFAULT_STATS = {
  total_tasks: 0,
  completed_tasks: 0,
  pending_tasks: 0,
  todays_tasks: 0,
  todays_completed: 0,
  completion_percentage: 0,
  daily_completion_percentage: 0,
  weekly_completed_tasks: 0,
  weekly_chart: [],
};

function App() {
  // Authentication and page routing state
  const [token, setToken] = useState(
    () => localStorage.getItem(TOKEN_STORAGE_KEY) || ""
  );
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [route, setRoute] = useState(() => window.location.pathname);
  const [loginNotice, setLoginNotice] = useState("");

  // Dashboard navigation & UI state
  const [activePage, setActivePage] = useState("dashboard");
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  // Data from Flask API
  const [tasks, setTasks] = useState([]);
  const [stats, setStats] = useState(DEFAULT_STATS);

  // Task form state
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("Work");
  const [priority, setPriority] = useState("Medium");
  const [dueDate, setDueDate] = useState(getTodayDate());
  const [status, setStatus] = useState("Pending");

  // Search and filter state
  const [searchText, setSearchText] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("All");
  const [statusFilter, setStatusFilter] = useState("All");
  const [categoryFilter, setCategoryFilter] = useState("All");

  // Update browser URL cleanly without page reload
  function navigateTo(path) {
    if (window.location.pathname !== path) {
      window.history.pushState({}, "", path);
    }
    setRoute(path);
  }

  // Keep route state synced with browser Back/Forward buttons
  useEffect(() => {
    function handlePopState() {
      setRoute(window.location.pathname);
    }
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  // Build headers with the verified Bearer token
  function getAuthHeaders(includeJson = false, activeToken = token) {
    const headers = {};
    if (activeToken) {
      headers.Authorization = `Bearer ${activeToken}`;
    }
    if (includeJson) {
      headers["Content-Type"] = "application/json";
    }
    return headers;
  }

  // Clear local auth state and send user to Login page
  function clearSessionAndRedirect(message = "") {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken("");
    setUser(null);
    setTasks([]);
    setStats(DEFAULT_STATS);
    setLoginNotice(message);
    navigateTo("/login");
  }

  // Verify saved token on page load/refresh so logged-in users stay signed in
  useEffect(() => {
    async function verifySavedSession() {
      const savedToken = localStorage.getItem(TOKEN_STORAGE_KEY);
      if (!savedToken) {
        setAuthChecking(false);
        return;
      }

      try {
        const response = await fetch(`${API_URL}/auth/me`, {
          headers: getAuthHeaders(false, savedToken),
        });

        if (!response.ok) {
          localStorage.removeItem(TOKEN_STORAGE_KEY);
          setToken("");
          setUser(null);
          return;
        }

        const data = await response.json();
        setToken(savedToken);
        setUser(data.user);
      } catch (err) {
        setError("Could not reach the backend server.");
      } finally {
        setAuthChecking(false);
      }
    }

    verifySavedSession();
  }, []);

  // Redirect unauthenticated users to /login and authenticated users to /dashboard
  useEffect(() => {
    if (authChecking) return;

    if (!user) {
      if (route !== "/login" && route !== "/register") {
        navigateTo("/login");
      }
    } else if (route !== "/dashboard") {
      navigateTo("/dashboard");
    }
  }, [authChecking, user, route]);

  // Fetch both tasks and dashboard stats for the logged-in user
  async function loadAllData(activeToken = token) {
    if (!activeToken) return;

    try {
      setLoading(true);
      setError("");
      const [tasksRes, statsRes] = await Promise.all([
        fetch(`${API_URL}/tasks`, {
          headers: getAuthHeaders(false, activeToken),
        }),
        fetch(`${API_URL}/dashboard`, {
          headers: getAuthHeaders(false, activeToken),
        }),
      ]);

      if (tasksRes.status === 401 || statsRes.status === 401) {
        clearSessionAndRedirect("Your session expired. Please log in again.");
        return;
      }

      if (!tasksRes.ok || !statsRes.ok) {
        throw new Error("Failed to fetch data from backend");
      }

      const tasksData = await tasksRes.json();
      const statsData = await statsRes.json();

      setTasks(tasksData);
      setStats(statsData);
    } catch (err) {
      setError(
        "Could not connect to Flask server. Make sure the backend is running."
      );
    } finally {
      setLoading(false);
    }
  }

  // Load user's tasks whenever they log in
  useEffect(() => {
    if (user && token) {
      loadAllData(token);
    }
  }, [user, token]);

  function handleLoginSuccess(newToken, loggedInUser) {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setToken(newToken);
    setUser(loggedInUser);
    setLoginNotice("");
    setError("");
    navigateTo("/dashboard");
  }

  async function handleLogout() {
    try {
      if (token) {
        await fetch(`${API_URL}/auth/logout`, {
          method: "POST",
          headers: getAuthHeaders(),
        });
      }
    } catch (err) {
      // Clear local session even if the server cannot be reached
    } finally {
      resetForm();
      setShowForm(false);
      clearSessionAndRedirect("You have been logged out.");
    }
  }

  function resetForm() {
    setEditingId(null);
    setTitle("");
    setDescription("");
    setCategory("Work");
    setPriority("Medium");
    setDueDate(getTodayDate());
    setStatus("Pending");
  }

  function handleOpenAddForm() {
    resetForm();
    setShowForm(true);
  }

  function handleStartEdit(task) {
    setEditingId(task.id);
    setTitle(task.title);
    setDescription(task.description || "");
    setCategory(task.category);
    setPriority(task.priority);
    setDueDate(task.due_date);
    setStatus(task.status);
    setShowForm(true);
  }

  // Create or update a task via Flask API
  async function handleSaveTask(event) {
    event.preventDefault();

    if (!title.trim()) {
      setError("Please enter a task title.");
      return;
    }

    const taskPayload = {
      title: title.trim(),
      description: description.trim(),
      category,
      priority,
      due_date: dueDate,
      status,
    };

    try {
      setSaving(true);
      setError("");
      const url = editingId
        ? `${API_URL}/tasks/${editingId}`
        : `${API_URL}/tasks`;
      const method = editingId ? "PUT" : "POST";

      const response = await fetch(url, {
        method,
        headers: getAuthHeaders(true),
        body: JSON.stringify(taskPayload),
      });

      if (response.status === 401) {
        clearSessionAndRedirect("Your session expired. Please log in again.");
        return;
      }

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.error || "Failed to save task");
      }

      resetForm();
      setShowForm(false);
      await loadAllData();
    } catch (err) {
      setError(err.message || "Could not save the task. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  // Mark task as Completed or Pending via PATCH endpoint
  async function handleToggleTaskStatus(taskId, nextStatus = "Completed") {
    try {
      setError("");
      const response = await fetch(`${API_URL}/tasks/${taskId}/complete`, {
        method: "PATCH",
        headers: getAuthHeaders(true),
        body: JSON.stringify({ status: nextStatus }),
      });

      if (response.status === 401) {
        clearSessionAndRedirect("Your session expired. Please log in again.");
        return;
      }

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.error || "Failed to update task status");
      }

      await loadAllData();
    } catch (err) {
      setError(err.message || "Could not update task status.");
    }
  }

  // Delete task via DELETE endpoint
  async function handleDeleteTask(taskId) {
    try {
      setError("");
      const response = await fetch(`${API_URL}/tasks/${taskId}`, {
        method: "DELETE",
        headers: getAuthHeaders(),
      });

      if (response.status === 401) {
        clearSessionAndRedirect("Your session expired. Please log in again.");
        return;
      }

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.error || "Failed to delete task");
      }

      await loadAllData();
    } catch (err) {
      setError(err.message || "Could not delete the task.");
    }
  }

  function handleResetFilters() {
    setSearchText("");
    setPriorityFilter("All");
    setStatusFilter("All");
    setCategoryFilter("All");
  }

  // Show loading screen while checking existing session token
  if (authChecking) {
    return (
      <div className="auth-page">
        <div className="panel empty-state">Checking your session...</div>
      </div>
    );
  }

  // Unauthenticated routes: Login Page & Registration Page
  if (!user) {
    if (route === "/register") {
      return (
        <RegisterPage
          onRegisterSuccess={(msg) => {
            setLoginNotice(msg);
            navigateTo("/login");
          }}
          onGoToLogin={() => {
            setLoginNotice("");
            navigateTo("/login");
          }}
        />
      );
    }

    return (
      <LoginPage
        initialMessage={loginNotice}
        initialError={error}
        onLoginSuccess={handleLoginSuccess}
        onGoToRegister={() => {
          setLoginNotice("");
          setError("");
          navigateTo("/register");
        }}
      />
    );
  }

  // Build unique category list for the filter dropdown
  const baseCategories = ["Work", "Study", "Personal", "Health", "General"];
  const taskCategories = tasks.map((t) => t.category);
  const allCategories = Array.from(
    new Set([...baseCategories, ...taskCategories])
  );

  // Filter tasks based on active page + search & dropdown filters
  const todayStr = getTodayDate();
  const normalizedSearch = searchText.trim().toLowerCase();
  const filteredTasks = tasks.filter((task) => {
    if (activePage === "today" && task.due_date !== todayStr) {
      return false;
    }

    const matchesSearch =
      !normalizedSearch ||
      task.title.toLowerCase().includes(normalizedSearch) ||
      (task.description || "").toLowerCase().includes(normalizedSearch);
    const matchesPriority =
      priorityFilter === "All" || task.priority === priorityFilter;
    const matchesStatus =
      statusFilter === "All" || task.status === statusFilter;
    const matchesCategory =
      categoryFilter === "All" || task.category === categoryFilter;

    return matchesSearch && matchesPriority && matchesStatus && matchesCategory;
  });

  return (
    <div className="app-layout">
      <Navbar
        activePage={activePage}
        onSelectPage={setActivePage}
        onOpenAddForm={handleOpenAddForm}
        taskCount={tasks.length}
        user={user}
        onLogout={handleLogout}
      />

      <main className="main-content">
        <header className="top-bar">
          <div>
            <h2>
              {activePage === "dashboard" && `Welcome, ${user.name}`}
              {activePage === "tasks" && "All Tasks"}
              {activePage === "today" && "Today's Tasks"}
            </h2>
            <p className="muted-text">Today: {todayStr}</p>
          </div>

          <div className="top-bar-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleOpenAddForm}
            >
              + Add Task
            </button>
            <button
              type="button"
              className="btn btn-outline"
              onClick={handleLogout}
            >
              Logout
            </button>
          </div>
        </header>

        {error && <div className="alert-error">{error}</div>}

        {/* Add / Edit Task Form */}
        {showForm && (
          <section className="panel form-panel">
            <div className="form-header">
              <h3>{editingId ? "Edit Task" : "Add New Task"}</h3>
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => {
                  resetForm();
                  setShowForm(false);
                }}
              >
                Cancel
              </button>
            </div>

            <form className="task-form" onSubmit={handleSaveTask}>
              <div className="form-group full-width">
                <label htmlFor="task-title">Title *</label>
                <input
                  id="task-title"
                  type="text"
                  placeholder="e.g., Practice SQL joins"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                />
              </div>

              <div className="form-group full-width">
                <label htmlFor="task-description">Description</label>
                <textarea
                  id="task-description"
                  rows="2"
                  placeholder="Optional details about this task..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label htmlFor="task-category">Category</label>
                <select
                  id="task-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  {baseCategories.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="task-priority">Priority</label>
                <select
                  id="task-priority"
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                >
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="task-due-date">Due Date</label>
                <input
                  id="task-due-date"
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="task-status">Status</label>
                <select
                  id="task-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                >
                  <option value="Pending">Pending</option>
                  <option value="Completed">Completed</option>
                </select>
              </div>

              <div className="form-actions full-width">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={saving}
                >
                  {saving
                    ? "Saving..."
                    : editingId
                    ? "Update Task"
                    : "Save Task"}
                </button>
              </div>
            </form>
          </section>
        )}

        {/* Show Dashboard stats on the Dashboard page */}
        {activePage === "dashboard" && <Dashboard stats={stats} />}

        {/* Search & Filters Section */}
        <section className="panel filters-panel">
          <div className="filters-grid">
            <input
              type="text"
              placeholder="Search tasks by title..."
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
            />

            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
            >
              <option value="All">All Priorities</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="All">All Statuses</option>
              <option value="Pending">Pending</option>
              <option value="Completed">Completed</option>
            </select>

            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="All">All Categories</option>
              {allCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>

            <button
              type="button"
              className="btn btn-outline"
              onClick={handleResetFilters}
            >
              Reset
            </button>
          </div>
        </section>

        {/* Task List Section */}
        <section className="tasks-section">
          <div className="section-header">
            <h3>
              {activePage === "today" ? "Today's Task List" : "Task List"} (
              {filteredTasks.length})
            </h3>
          </div>

          {loading ? (
            <p className="empty-state">Loading tasks...</p>
          ) : filteredTasks.length === 0 ? (
            <div className="panel empty-state">
              <p>No tasks found. Click "+ Add Task" to create one!</p>
            </div>
          ) : (
            <div className="tasks-grid">
              {filteredTasks.map((task) => (
                <TaskCard
                  key={task.id}
                  task={task}
                  onToggleStatus={handleToggleTaskStatus}
                  onEdit={handleStartEdit}
                  onDelete={handleDeleteTask}
                />
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

export default App;

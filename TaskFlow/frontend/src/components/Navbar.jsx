import React from "react";

// Sidebar navigation component for switching views, showing the user, and logging out
function Navbar({
  activePage,
  onSelectPage,
  onOpenAddForm,
  taskCount,
  user,
  onLogout,
}) {
  const menuItems = [
    { id: "dashboard", label: "Dashboard" },
    { id: "tasks", label: "All Tasks" },
    { id: "today", label: "Today's Tasks" },
  ];

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-logo">TF</div>
        <div>
          <h1 className="brand-title">TaskFlow</h1>
          <p className="brand-subtitle">Daily Task Manager</p>
        </div>
      </div>

      {user && (
        <div className="sidebar-user">
          <span className="sidebar-user-label">Signed in as</span>
          <strong className="sidebar-user-name">{user.name}</strong>
          <span className="sidebar-user-email">{user.email}</span>
        </div>
      )}

      <nav className="sidebar-nav">
        {menuItems.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`nav-button ${activePage === item.id ? "active" : ""}`}
            onClick={() => onSelectPage(item.id)}
          >
            <span>{item.label}</span>
            {item.id === "tasks" && (
              <span className="nav-badge">{taskCount}</span>
            )}
          </button>
        ))}
      </nav>

      <div className="sidebar-footer">
        <button
          type="button"
          className="btn btn-primary btn-full"
          onClick={onOpenAddForm}
        >
          + Add New Task
        </button>

        <button
          type="button"
          className="btn btn-logout btn-full"
          onClick={onLogout}
        >
          Logout
        </button>
      </div>
    </aside>
  );
}

export default Navbar;

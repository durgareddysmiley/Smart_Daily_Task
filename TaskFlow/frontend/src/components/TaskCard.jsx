import React from "react";

// Renders a single task item with badges and action buttons
function TaskCard({ task, onToggleStatus, onEdit, onDelete }) {
  const isCompleted = task.status === "Completed";
  const priorityClass = (task.priority || "Medium").toLowerCase();
  const nextStatus = isCompleted ? "Pending" : "Completed";

  return (
    <article className={`task-card ${isCompleted ? "task-done" : ""}`}>
      <div className="task-card-top">
        <div className="task-badges">
          <span className={`badge badge-priority-${priorityClass}`}>
            {task.priority}
          </span>
          <span className="badge badge-category">{task.category}</span>
        </div>

        <span
          className={`badge ${
            isCompleted ? "badge-completed" : "badge-pending"
          }`}
        >
          {task.status}
        </span>
      </div>

      <h3 className="task-title">{task.title}</h3>

      <p className="task-description">
        {task.description || "No description provided."}
      </p>

      <div className="task-meta">
        <span>Due: {task.due_date}</span>
        <span>ID: #{task.id}</span>
      </div>

      <div className="task-actions">
        <button
          type="button"
          className={`btn ${isCompleted ? "btn-outline" : "btn-success"}`}
          onClick={() => onToggleStatus(task.id, nextStatus)}
        >
          {isCompleted ? "Mark Pending" : "Mark Complete"}
        </button>

        <button
          type="button"
          className="btn btn-outline"
          onClick={() => onEdit(task)}
        >
          Edit
        </button>

        <button
          type="button"
          className="btn btn-danger"
          onClick={() => onDelete(task.id)}
        >
          Delete
        </button>
      </div>
    </article>
  );
}

export default TaskCard;

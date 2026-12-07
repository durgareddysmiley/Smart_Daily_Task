import React from "react";

// Displays dashboard statistics and weekly progress chart from the Flask API
function Dashboard({ stats }) {
  // Find the highest number in the 7-day chart so bars scale proportionally
  const chartData = stats.weekly_chart || [];
  const maxBarValue = Math.max(
    1,
    ...chartData.map((item) => Math.max(item.total, item.completed))
  );

  return (
    <section className="dashboard-section">
      <div className="section-header">
        <h2>Dashboard Overview</h2>
        <p>Live summary of your daily and weekly task progress</p>
      </div>

      {/* Stat Cards Grid */}
      <div className="stats-grid">
        <div className="stat-card">
          <span className="stat-label">Total Tasks</span>
          <strong className="stat-value">{stats.total_tasks}</strong>
        </div>

        <div className="stat-card stat-completed">
          <span className="stat-label">Completed Tasks</span>
          <strong className="stat-value">{stats.completed_tasks}</strong>
        </div>

        <div className="stat-card stat-pending">
          <span className="stat-label">Pending Tasks</span>
          <strong className="stat-value">{stats.pending_tasks}</strong>
        </div>

        <div className="stat-card stat-today">
          <span className="stat-label">Today's Tasks</span>
          <strong className="stat-value">{stats.todays_tasks}</strong>
        </div>

        <div className="stat-card">
          <span className="stat-label">Overall Completion</span>
          <strong className="stat-value">{stats.completion_percentage}%</strong>
        </div>
      </div>

      {/* Progress Tracking Row */}
      <div className="progress-grid">
        {/* Daily & Weekly Progress Summary */}
        <div className="panel">
          <h3>Progress Tracking</h3>

          <div className="progress-item">
            <div className="progress-row">
              <span>Daily Completion Rate (Today)</span>
              <strong>{stats.daily_completion_percentage}%</strong>
            </div>
            <div className="progress-bar-bg">
              <div
                className="progress-bar-fill"
                style={{ width: `${stats.daily_completion_percentage}%` }}
              />
            </div>
            <small className="muted-text">
              {stats.todays_completed} of {stats.todays_tasks} tasks due today completed
            </small>
          </div>

          <div className="progress-item">
            <div className="progress-row">
              <span>Overall Task Completion</span>
              <strong>{stats.completion_percentage}%</strong>
            </div>
            <div className="progress-bar-bg">
              <div
                className="progress-bar-fill secondary"
                style={{ width: `${stats.completion_percentage}%` }}
              />
            </div>
          </div>

          <div className="weekly-highlight">
            <span>Weekly Completed Tasks (Last 7 Days)</span>
            <strong>{stats.weekly_completed_tasks}</strong>
          </div>
        </div>

        {/* Simple Weekly Bar Chart built with plain HTML/CSS */}
        <div className="panel">
          <h3>Weekly Activity Chart</h3>
          <p className="muted-text chart-subtitle">
            Completed vs. scheduled tasks over the last 7 days
          </p>

          <div className="bar-chart">
            {chartData.map((item) => {
              const totalHeight = Math.round((item.total / maxBarValue) * 100);
              const completedHeight = Math.round(
                (item.completed / maxBarValue) * 100
              );

              return (
                <div key={item.date} className="bar-column">
                  <div className="bar-track" title={`${item.date}: ${item.completed}/${item.total} completed`}>
                    <div
                      className="bar-total"
                      style={{ height: `${totalHeight}%` }}
                    />
                    <div
                      className="bar-completed"
                      style={{ height: `${completedHeight}%` }}
                    />
                  </div>
                  <span className="bar-count">
                    {item.completed}/{item.total}
                  </span>
                  <span className="bar-label">{item.day}</span>
                </div>
              );
            })}
          </div>

          <div className="chart-legend">
            <span>
              <i className="legend-dot completed" /> Completed
            </span>
            <span>
              <i className="legend-dot total" /> Scheduled
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

export default Dashboard;

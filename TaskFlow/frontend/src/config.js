// Uses VITE_API_URL in production (Vercel) and falls back to local Flask server
export const API_URL = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:5000"
).replace(/\/+$/, "");

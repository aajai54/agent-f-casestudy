Build a complete, responsive React + TypeScript + Vite frontend application in the existing `frontend` skeleton project using `pnpm`.

### 1. Tech Stack & Setup
- **Framework:** React (latest) + TypeScript + Vite (existing skeleton).
- **Routing:** `react-router-dom` with routes `/` (Dashboard/Home), `/data` (Data), and `/history` (History).
- **Styling & UI:** Clean, modern dashboard UI (e.g., Tailwind CSS + `lucide-react` icons). Keep styling modular and maintainable.
- **Charts:** Use a lightweight React charting library (e.g., `recharts`).
- **State / Data Fetching:** Create a centralized API service layer (`src/services/api.ts`) with TypeScript interfaces for all endpoints, clean error handling, and loading states.

### 2. Startup Flow & Global Error/Loading Gates
- **Initial Loading Screen:** On initial app mount, render a centered full-screen loading spinner/skeleton before rendering the main layout.
- **Startup Health & Auth Check:** Immediately call `GET /api/user/me` on startup:
  - **Failure / Timeout / Network Error:** Render a full-screen error state displaying `"No response from backend"` with a `"Retry"` button that re-triggers `/api/user/me`. Do not render the dashboard or call other APIs if this fails.
  - **Success:** Store the returned user profile (`{ name: string; email: string }`), render the main application shell, and trigger the dashboard data API calls (KPIs, metadata dates, and charts).

### 3. Global Application Layout
- **Top Header:**
  - **Left:** Application Name (e.g., `"Financial Analytics Portal"` — make it easily configurable via a constant).
  - **Right:** Logged-in user's **Name** and **Email** populated from `/api/user/me`.
- **Left Sidebar (Icon Navigation):**
  - Fixed vertical sidebar with 3 navigation items using clean icons and tooltips/labels:
    1. **Home** (`/`) — Active by default.
    2. **Data** (`/data`) — Navigates to `/data`.
    3. **History** (`/history`) — Navigates to `/history`.
  - Highlight the active route clearly.

### 4. Page 1: Dashboard / Landing Page (`/`)
Render the following sections from top to bottom:
1. **Top Filter & Metadata Bar (Directly below the header, above KPIs):**
   - **Left side:** Date Range Filter with `From` and `To` date inputs (plus a quick-reset option). Default `From` to **6 months ago** from today and `To` to **today**. Changing either date re-fetches KPIs and Charts with `from` and `to` query parameters.
   - **Right side:** Display **Last Imported Date** and **Last Record Date** fetched from the backend metadata endpoint (e.g., `GET /api/dashboard/metadata`).
2. **KPI Grid:**
   - Display **6 KPI cards** arranged in a **4-column grid (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`)** so they wrap cleanly across 2 rows (4 cards in Row 1, 2 cards in Row 2).
   - Fetch KPI values from `GET /api/v1/dashboard/kpi?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD` (each card showing title, formatted value, and optional delta/trend badge).
3. **Charts Section (Below KPIs):**
   - Render responsive analytical charts (e.g., a trend line/area chart and a category/status bar chart) powered by `GET /api/v1/dashboard/charts/{chart}?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`.
   - Include loading skeletons and empty-state fallbacks while data updates on date filter changes.
4. **Dashboard Details Section (Below Charts):**
   - Add a dedicated, well-structured `"Dashboard Details"` container/section at the bottom of the page with a clear header and clean placeholder/extensible layout ready for future detail widgets or summaries.

### 5. Page 2: Data Page (`/data`)
- **Tabs:** Render 4 horizontal tabs at the top of the page:
  1. `Partners` (**selected by default**)
  2. `Invoices`
  3. `Transactions`
  4. `Forex Rate`
- **Backend-Driven DataTable:**
  - Below the tabs, render a reusable server-side DataTable component supporting pagination (`page`, `pageSize`), sorting, search/filter query, loading state, and empty/error states.
  - Switching tabs fetches data from the corresponding backend endpoint (e.g., `GET /api/data/partners`, `GET /api/data/invoices`, `GET /api/data/transactions`, `GET /api/data/forex-rates`) with realistic typed columns for each tab.

### 6. Page 3: History / Review Page (`/history`)
- **Tabs:** Render 2 horizontal tabs:
  1. `History` (**selected by default**)
  2. `Error`
- **Tab Content:**
  - Render a clean backend-connected table/list for each tab (`GET /api/history` and `GET /api/history/errors`) showing timestamps, action/job details, status badges, and error messages/stack summaries on the `Error` tab.

### 7. Code Quality & Deliverables
- Organize code cleanly under `src/` (`components/`, `pages/`, `services/`, `types/`, `hooks/`).
- Provide clean TypeScript interfaces for all API payloads and include a Vite proxy configuration in `vite.config.ts` forwarding `/api` to `http://localhost:8000` (configurable via `VITE_API_BASE_URL`) so local development works seamlessly against the backend.
- Ensure `pnpm build` passes with zero TypeScript or linting errors.

### Stpes
1. select a theme from theme factory
2. Design UX and comirm for implementation
3. Start developing UI using react component after confirmation
4. Unit test of rendering


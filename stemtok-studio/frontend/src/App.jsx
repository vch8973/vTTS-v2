import { Routes, Route, NavLink } from "react-router-dom";
import CreatePage from "./pages/CreatePage.jsx";
import ProjectPage from "./pages/ProjectPage.jsx";
import HistoryPage from "./pages/HistoryPage.jsx";
import TikTokSettingsPage from "./pages/TikTokSettingsPage.jsx";

export default function App() {
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">◢◤</span> StemTok <span className="accent">Studio</span>
        </div>
        <nav>
          <NavLink to="/" end>New</NavLink>
          <NavLink to="/history">History</NavLink>
          <NavLink to="/settings/tiktok">TikTok Upload</NavLink>
        </nav>
      </header>
      <main className="content">
        <Routes>
          <Route path="/" element={<CreatePage />} />
          <Route path="/project/:id" element={<ProjectPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/settings/tiktok" element={<TikTokSettingsPage />} />
        </Routes>
      </main>
      <footer className="footer">
        Local-first · runs entirely on your machine · use only audio you have rights to.
      </footer>
    </div>
  );
}

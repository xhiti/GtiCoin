import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { API_URL } from "./api";
import { Explorer } from "./pages/Explorer";
import { Mempool } from "./pages/Mempool";
import { Overview } from "./pages/Overview";
import { Send } from "./pages/Send";
import "./styles.css";

function App() {
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to="/" className="brand">
            <img src="/aquila.svg" alt="" width="28" height="28" />
            Aquila
          </NavLink>
          <nav aria-label="Main">
            <NavLink to="/" end>
              Wallet
            </NavLink>
            <NavLink to="/send">Send</NavLink>
            <NavLink to="/mempool">Pending</NavLink>
            <NavLink to="/explorer">Explorer</NavLink>
          </nav>
        </div>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/send" element={<Send />} />
          <Route path="/mempool" element={<Mempool />} />
          <Route path="/explorer" element={<Explorer />} />
          <Route path="*" element={<p>Page not found.</p>} />
        </Routes>
      </main>
      <footer className="footer muted">Connected to {API_URL}</footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);

import { StrictMode, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "./tokens.css";
import "./base.css";
import "./app.css";
import { usePath } from "./lib";
import Start from "./pages/Start";
import Chat from "./pages/Chat";
import Console from "./pages/Console";

// ?theme=dark switches the palette; light is the default.
const theme = new URLSearchParams(location.search).get("theme");
if (theme === "dark" || theme === "light") document.documentElement.dataset.theme = theme;
// the browser bar matches the page paper
if (theme === "dark") document.querySelector('meta[name="theme-color"]')?.setAttribute("content", getComputedStyle(document.documentElement).getPropertyValue("--color-paper").trim() || "#16181c");

function App() {
  const path = usePath().split("?")[0];
  // after an in-app page change, start screen readers and the keyboard at the new page's heading
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    const t = setTimeout(() => { const h = document.querySelector<HTMLElement>("h1"); if (h) { h.tabIndex = -1; h.focus(); } }, 50);
    return () => clearTimeout(t);
  }, [path]);
  const chat = path.match(/^\/chat\/([^/]+)\/?$/);
  if (chat) return <Chat id={decodeURIComponent(chat[1])} />;
  if (path === "/console" || path === "/console/metrics") return <Console tab={path.endsWith("/metrics") ? "metrics" : "conversations"} />;
  return <Start />;
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);

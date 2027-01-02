import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import "./styles.css";

const root = document.getElementById("root");
if (!root) {
  throw new Error("index.html has no element with the id root");
}

const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

createRoot(root).render(
  <StrictMode>
    <App path={window.location.pathname} replay={!reduced} />
  </StrictMode>,
);

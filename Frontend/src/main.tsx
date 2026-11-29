import { createRoot } from "react-dom/client";
import App from "./App.tsx";
import "./index.css";
import { applyTheme, getPreferredDark } from "./lib/theme";

applyTheme(getPreferredDark());

createRoot(document.getElementById("root")!).render(<App />);

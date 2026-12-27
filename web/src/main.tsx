import "@fontsource-variable/hanken-grotesk/index.css";
import "@fontsource-variable/source-serif-4/index.css";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { httpDesk } from "./desk";
import "./styles.css";

createRoot(document.getElementById("root")!).render(<App desk={httpDesk()} first={null} />);

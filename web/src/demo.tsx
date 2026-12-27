import { createRoot } from "react-dom/client";
import { App } from "./App";
import data from "./demo-data.json";
import { type DemoContract, demoDesk, type Person } from "./desk";
import "./fonts-latin.css";
import "./styles.css";

const people: Person[] = [{ name: "Ana", role: "reviewer" }, { name: "Ben", role: "approver" }, { name: "Cho", role: "reader" }];
const desk = demoDesk(data.contracts as unknown as DemoContract[]);
createRoot(document.getElementById("root")!).render(
  <App desk={desk} people={people} switchTo={(p) => Object.assign(desk.me, p)} first={{ ...people[0] }} study={data} />,
);

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ApiClient } from "./api/client";
import { App } from "./app/App";
import "./styles.css";

const root = document.getElementById("root");
if (!root) throw new Error("The page has no #root element.");

const client = new ApiClient((input, init) => fetch(input, init));

createRoot(root).render(
  <StrictMode>
    <App client={client} />
  </StrictMode>,
);

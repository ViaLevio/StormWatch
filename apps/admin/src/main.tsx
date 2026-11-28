import { createRoot } from "react-dom/client";

const container = document.getElementById("root");
if (!container) throw new Error("Missing application root");

createRoot(container).render(
  <main>
    <h1>StormWatch Admin</h1>
    <p>Provider status will appear when the backend status endpoint is available.</p>
  </main>,
);

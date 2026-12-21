// Storybook-style page for /design: every component and state (issue #3002).
import { Button, Chip, Switch, Segmented, Card, EmptyState, Field, CHIP_STATES } from "./components.js";

function section(title, inner) {
  return `<section class="ds-story"><h2>${title}</h2><div class="ds-story__row">${inner}</div></section>`;
}

export function renderDesignPage(now = Date.now()) {
  return [
    section("Button", Button({ label: "Primary", variant: "primary" }) + Button({ label: "Secondary" }) + Button({ label: "Link", variant: "link" }) + Button({ label: "Disabled", disabled: true })),
    section("Chip", CHIP_STATES.map((s) => Chip({ state: s })).join("")),
    section("Switch", Switch({ label: "Off" }) + Switch({ label: "On", checked: true }) + Switch({ label: "Disabled", disabled: true })),
    section("Segmented", Segmented({ options: ["Day", "Week", "Month"], value: "Week" })),
    section("Card", Card({ title: "Sprint summary", body: "Body text", timestamp: now - 5 * 60000, now }) + Card({ title: "Older run", body: "Body text", timestamp: "2025-12-21T05:49:00+07:00", now })),
    section("Empty state", EmptyState({ title: "No runs yet", hint: "Start a sprint to see runs here." })),
    section("Field", Field({ label: "Name", value: "Commander" }) + Field({ label: "Token", hint: "Stored locally" }) + Field({ label: "Email", error: "Enter a valid email" })),
  ].join("");
}

if (typeof document !== "undefined") {
  const root = document.getElementById("design-root");
  if (root) root.innerHTML = renderDesignPage();
}

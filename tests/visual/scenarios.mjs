export const previewUrl = "http://127.0.0.1:4173/";
export const renderModes = ["webgl", "fallback"];

export const viewports = [
  { width: 360, height: 800, name: "360x800" },
  { width: 768, height: 1024, name: "768x1024" },
  { width: 1024, height: 768, name: "1024x768" },
  { width: 1440, height: 900, name: "1440x900" },
];

export const sectionShots = [
  { name: "02-directions", id: "directions", settleMs: 1200 },
  { name: "03-projects", id: "projects", settleMs: 1200 },
  { name: "04-expertise", id: "expertise", settleMs: 1200 },
  { name: "05-recognition", id: "recognition", settleMs: 1200 },
  { name: "06-globe", id: "international", settleMs: 1500 },
];

export const shotNames = [
  "01-start",
  ...sectionShots.map(({ name }) => name),
  "07-menu-open",
  "08-city-tokyo",
];

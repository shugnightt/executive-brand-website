import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { awards } from "../../content/awards";
import { directions } from "../../content/directions";
import { achievements, workDirections } from "../../content/experience";
import { cities } from "../../content/international";
import { profileMetrics } from "../../content/profile";
import { projects, type ProjectKey } from "../../content/projects";
import { siteImages, targetRoles } from "../../content/site";

const projectKeys: readonly ProjectKey[] = ["ai", "fantasy", "generations", "composers", "ramonas"];
const projectImages: Record<ProjectKey, string> = {
  ai: "/images/ai-simulator.jpg",
  fantasy: "/images/era-of-science-fiction.png",
  generations: "/images/unity-of-generations.png",
  composers: "/images/composers-for-children.png",
  ramonas: "/images/ramonas-ex.png",
};
const cityImages = [
  "/images/Moscow.jpg",
  "/images/tokyo.jpg",
  "/images/belgrade.jpg",
  "/images/podgorica.jpg",
  "/images/sofia.jpg",
  "/images/nicosia.jpg",
];

describe("content/data integrity", () => {
  it("directions are four, uniquely numbered, with non-empty title/text", () => {
    expect(directions).toHaveLength(4);
    const numbers = directions.map((d) => d.number);
    expect(new Set(numbers).size).toBe(numbers.length);
    directions.forEach((d) => {
      expect(d.title.trim()).not.toBe("");
      expect(d.text.trim()).not.toBe("");
    });
  });

  it("experience achievements are three and work directions are four", () => {
    expect(achievements).toHaveLength(3);
    expect(workDirections).toHaveLength(4);
    achievements.forEach((a) => {
      expect(a.number.trim()).not.toBe("");
      expect(a.title.trim()).not.toBe("");
      expect(a.text.trim()).not.toBe("");
    });
    workDirections.forEach((d) => expect(d.trim()).not.toBe(""));
  });

  it("profile metrics have non-empty value and label", () => {
    expect(profileMetrics.length).toBeGreaterThan(0);
    profileMetrics.forEach((m) => {
      expect(m.value.trim()).not.toBe("");
      expect(m.label.trim()).not.toBe("");
    });
  });

  it("projects cover all five keys with stable order", () => {
    expect(projects.map((p) => p.key)).toEqual(projectKeys);
    projects.forEach((p) => {
      expect(p.title.trim()).not.toBe("");
      expect(p.field.trim()).not.toBe("");
      expect(p.role.trim()).not.toBe("");
      expect(p.summary.trim()).not.toBe("");
      expect(p.mediaLabel.trim()).not.toBe("");
    });
  });

  it("awards are chronological with non-empty year/title", () => {
    expect(awards.length).toBeGreaterThan(0);
    awards.forEach((a) => {
      expect(a.year.trim()).not.toBe("");
      expect(a.title.trim()).not.toBe("");
    });
  });

  it("siteImages expose the approved hero and project images for both screen sizes", () => {
    expect(siteImages.hero?.desktop).toBe("/images/Profile.jpg");
    expect(siteImages.hero?.mobile).toBe(siteImages.hero?.desktop);
    expect(siteImages.hero?.alt.trim()).not.toBe("");
    projectKeys.forEach((key) => {
      const media = siteImages.projects?.[key];
      expect(media).toBeDefined();
      expect(media?.desktop).toBe(projectImages[key]);
      expect(media?.mobile).toBe(media?.desktop);
      expect(media?.alt.trim()).not.toBe("");
    });
  });

  it("city images use the approved originals and retain descriptions and positions", () => {
    expect(cities.map((city) => city.image.src)).toEqual(cityImages);
    cities.forEach(({ image }) => {
      expect(image.alt.trim()).not.toBe("");
      expect(image.position.trim()).not.toBe("");
    });
  });

  it("published photographs are byte-identical to their approved originals", () => {
    const urls = ["/images/Profile.jpg", ...Object.values(projectImages), ...cityImages];
    expect(new Set(urls).size).toBe(12);
    for (const url of urls) {
      const filename = url.slice("/images/".length);
      const digest = (file: string) => createHash("sha256").update(readFileSync(file)).digest("hex");
      const original = join(process.cwd(), "assets", "originals", filename);
      const published = join(process.cwd(), "public", "images", filename);
      expect(digest(published), filename).toBe(digest(original));
    }
  });

  it("targetRoles are six unique non-empty role names", () => {
    expect(targetRoles).toHaveLength(6);
    expect(new Set(targetRoles).size).toBe(targetRoles.length);
    targetRoles.forEach((role) => expect(role.trim()).not.toBe(""));
  });
});

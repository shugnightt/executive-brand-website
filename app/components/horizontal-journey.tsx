"use client";

import { type ReactNode, useEffect, useRef } from "react";

const PROFILE_HOLD_END = 0.15;
const FIRST_TRANSITION_END = 0.32;
const DIRECTIONS_HOLD_END = 0.52;
const SECOND_TRANSITION_END = 0.69;
const EXPERIENCE_ROLE_HOLD_END = 0.78;
const EXPERIENCE_REVEAL_END = 0.93;

function smoothstep(value: number) {
  const clamped = Math.min(Math.max(value, 0), 1);
  return clamped * clamped * (3 - 2 * clamped);
}

export function HorizontalJourney({ children }: { children: ReactNode }) {
  const journeyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const journey = journeyRef.current;
    if (!journey) return;

    const horizontalMode = window.matchMedia(
      "(min-width: 64.01rem) and (min-height: 40.01rem) and (prefers-reduced-motion: no-preference)",
    );
    let frame = 0;
    let resizeFrame = 0;

    const scrollWithoutAnimation = (top: number) => {
      const root = document.documentElement;
      const previousScrollBehavior = root.style.scrollBehavior;
      root.style.scrollBehavior = "auto";
      window.scrollTo(0, top);
      window.requestAnimationFrame(() => {
        root.style.scrollBehavior = previousScrollBehavior;
      });
    };

    const setPanelAccessibility = (activePanel: number | null) => {
      const panels = Array.from(
        journey.querySelectorAll<HTMLElement>(".horizontal-panel"),
      );

      panels.forEach((panel, index) => {
        panel.inert = activePanel !== null && index !== activePanel;
        if (activePanel !== null && index !== activePanel) {
          panel.setAttribute("aria-hidden", "true");
        } else {
          panel.removeAttribute("aria-hidden");
        }
      });
    };

    const update = () => {
      frame = 0;

      if (!horizontalMode.matches) {
        journey.dataset.mode = "static";
        journey.style.removeProperty("height");
        journey.style.setProperty("--journey-x", "0px");
        journey.style.setProperty("--experience-progress", "1");
        journey.dataset.experienceState = "all";
        setPanelAccessibility(null);
        const role = journey.querySelector<HTMLElement>("[data-experience-role]");
        const results = journey.querySelector<HTMLElement>(".experience-result-list");
        if (role) role.inert = false;
        if (results) results.inert = false;
        return;
      }

      journey.dataset.mode = "horizontal";

      const sticky = journey.querySelector<HTMLElement>(".horizontal-journey-sticky");
      const stageWidth = sticky?.clientWidth ?? document.documentElement.clientWidth;
      journey.style.setProperty("--journey-stage-width", `${stageWidth}px`);
      const timelineHeight = Math.max(window.innerHeight * 6, stageWidth * 3.4);
      journey.style.height = `${Math.round(timelineHeight)}px`;

      const rect = journey.getBoundingClientRect();
      const scrollableDistance = Math.max(journey.offsetHeight - window.innerHeight, 1);
      const rawProgress = Math.min(Math.max(-rect.top / scrollableDistance, 0), 1);

      let panelPosition = 0;
      if (rawProgress <= PROFILE_HOLD_END) {
        panelPosition = 0;
      } else if (rawProgress < FIRST_TRANSITION_END) {
        panelPosition = smoothstep(
          (rawProgress - PROFILE_HOLD_END) /
            (FIRST_TRANSITION_END - PROFILE_HOLD_END),
        );
      } else if (rawProgress <= DIRECTIONS_HOLD_END) {
        panelPosition = 1;
      } else if (rawProgress < SECOND_TRANSITION_END) {
        panelPosition =
          1 +
          smoothstep(
            (rawProgress - DIRECTIONS_HOLD_END) /
              (SECOND_TRANSITION_END - DIRECTIONS_HOLD_END),
          );
      } else {
        panelPosition = 2;
      }

      const experienceProgress =
        rawProgress <= EXPERIENCE_ROLE_HOLD_END
          ? 0
          : rawProgress >= EXPERIENCE_REVEAL_END
            ? 1
            : smoothstep(
                (rawProgress - EXPERIENCE_ROLE_HOLD_END) /
                  (EXPERIENCE_REVEAL_END - EXPERIENCE_ROLE_HOLD_END),
              );

      journey.style.setProperty(
        "--journey-x",
        `${-(panelPosition * stageWidth)}px`,
      );
      journey.style.setProperty(
        "--experience-progress",
        experienceProgress.toFixed(4),
      );
      journey.dataset.experienceState =
        experienceProgress >= 0.42 ? "results" : "role";
      const activePanel = Math.round(panelPosition);
      setPanelAccessibility(activePanel);

      const journeyIsPinned = rect.top <= 0 && rect.bottom >= window.innerHeight;
      if (journeyIsPinned && !resizeFrame) {
        const hashes = ["#profile", "#directions", "#experience"];
        const activeHash = hashes[activePanel];
        if (activeHash && window.location.hash !== activeHash) {
          window.history.replaceState(
            null,
            "",
            `${window.location.pathname}${window.location.search}${activeHash}`,
          );
        }
      }

      const role = journey.querySelector<HTMLElement>("[data-experience-role]");
      const results = journey.querySelector<HTMLElement>(".experience-result-list");
      const resultsAreActive = experienceProgress >= 0.42;
      if (role) role.inert = resultsAreActive;
      if (results) results.inert = !resultsAreActive;
    };

    const requestUpdate = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };

    const handleResize = () => {
      if (resizeFrame) window.cancelAnimationFrame(resizeFrame);

      const rect = journey.getBoundingClientRect();
      const keepCurrentPanel =
        journey.dataset.mode === "horizontal" &&
        rect.top <= 0 &&
        rect.bottom >= window.innerHeight;
      const hashBeforeResize = window.location.hash;
      resizeFrame = window.requestAnimationFrame(() => {
        resizeFrame = window.requestAnimationFrame(() => {
          update();
          if (keepCurrentPanel && horizontalMode.matches) {
            jumpToHash(hashBeforeResize);
          }
          resizeFrame = 0;
        });
      });
    };

    const jumpToHash = (hash = window.location.hash) => {
      if (!horizontalMode.matches) return;

      const progressByHash: Record<string, number> = {
        "#profile": 0,
        "#directions": (FIRST_TRANSITION_END + DIRECTIONS_HOLD_END) / 2,
        "#experience": (SECOND_TRANSITION_END + EXPERIENCE_ROLE_HOLD_END) / 2,
      };
      const targetProgress = progressByHash[hash];
      if (targetProgress === undefined) return;

      const journeyTop = window.scrollY + journey.getBoundingClientRect().top;
      const scrollableDistance = Math.max(journey.offsetHeight - window.innerHeight, 1);
      scrollWithoutAnimation(journeyTop + scrollableDistance * targetProgress);
      requestUpdate();
    };

    const handleHashChange = () => jumpToHash();

    update();
    window.requestAnimationFrame(() => jumpToHash());
    window.addEventListener("scroll", requestUpdate, { passive: true });
    window.addEventListener("resize", handleResize, { passive: true });
    window.addEventListener("hashchange", handleHashChange);
    horizontalMode.addEventListener("change", handleResize);

    return () => {
      window.removeEventListener("scroll", requestUpdate);
      window.removeEventListener("resize", handleResize);
      window.removeEventListener("hashchange", handleHashChange);
      horizontalMode.removeEventListener("change", handleResize);
      if (frame) window.cancelAnimationFrame(frame);
      if (resizeFrame) window.cancelAnimationFrame(resizeFrame);
    };
  }, []);

  return (
    <div
      ref={journeyRef}
      className="horizontal-journey"
      data-experience-state="role"
      data-mode="static"
    >
      <div className="horizontal-journey-sticky">
        <div className="horizontal-journey-track">{children}</div>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useRef } from "react";

type ProfileMetric = {
  target: number;
  suffix: string;
  label: string;
};

const profileMetrics: ProfileMetric[] = [
  { target: 20, suffix: "+", label: "лет управленческого опыта" },
  { target: 13, suffix: "+", label: "лет во главе Центра «Подросток»" },
  { target: 10_000, suffix: "+", label: "участников проектов и мероприятий" },
  { target: 1_000, suffix: "+", label: "детей получили поддержку" },
  { target: 250, suffix: "+", label: "человек в волонтёрском активе" },
];

const statementLines = [
  "Руководитель стратегических проектов с опытом управления",
  "организациями, международными проектами, образовательными,",
  "культурными и социально значимыми инициативами.",
];

const clamp = (value: number) => Math.min(1, Math.max(0, value));
const range = (value: number, start: number, end: number) =>
  clamp((value - start) / Math.max(0.0001, end - start));
const easeOut = (value: number) => 1 - Math.pow(1 - clamp(value), 3);

const numberFormatter = new Intl.NumberFormat("ru-RU");

function formatMetric(value: number, suffix: string) {
  return `${numberFormatter.format(value)}${suffix}`;
}

export function ProfileStory() {
  const sectionRef = useRef<HTMLElement>(null);
  const metricRefs = useRef<Array<HTMLElement | null>>([]);
  const metricNumberRefs = useRef<Array<HTMLSpanElement | null>>([]);
  const statementLineRefs = useRef<Array<HTMLSpanElement | null>>([]);
  const renderedValuesRef = useRef<number[]>(profileMetrics.map(() => -1));

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const narrowScreen = window.matchMedia("(max-width: 48rem)");
    const shortViewport = window.matchMedia("(max-height: 40rem)");
    let frame = 0;
    let metricFrame = 0;
    let metricTimeline = 0;
    let metricAnimationFrom = 0;
    let metricAnimationTarget = 0;
    let metricAnimationStart = 0;
    let metricsInitialized = false;
    let lastScrollY = window.scrollY;

    const setMetricValue = (index: number, value: number) => {
      if (renderedValuesRef.current[index] === value) return;
      renderedValuesRef.current[index] = value;
      const number = metricNumberRefs.current[index];
      if (number) number.textContent = formatMetric(value, profileMetrics[index].suffix);
    };

    const renderFinalState = () => {
      section.style.setProperty("--profile-title-opacity", "1");
      section.style.setProperty("--profile-title-blur", "0px");
      section.style.setProperty("--profile-title-y", "0rem");
      section.style.setProperty("--profile-summary-opacity", "1");
      section.style.setProperty("--profile-summary-blur", "0px");
      section.style.setProperty("--profile-summary-y", "0rem");

      profileMetrics.forEach((metric, index) => {
        setMetricValue(index, metric.target);
        const card = metricRefs.current[index];
        card?.style.setProperty("--metric-opacity", "1");
        card?.style.setProperty("--metric-blur", "0px");
        card?.style.setProperty("--metric-shift", "0rem");
      });

      statementLineRefs.current.forEach((line) => {
        line?.style.setProperty("--line-opacity", "1");
        line?.style.setProperty("--line-y", "0%");
      });
    };

    const renderMetrics = (timeline: number) => {
      profileMetrics.forEach((metric, index) => {
        const segmentStart = index / profileMetrics.length;
        const segmentEnd = (index + 1) / profileMetrics.length;
        const localProgress = range(timeline, segmentStart, segmentEnd);
        const entryProgress = easeOut(range(localProgress, 0, 0.2));
        const countProgress = easeOut(range(localProgress, 0.2, 0.76));
        const quantum =
          metric.target >= 10_000
            ? 100
            : metric.target >= 1_000
              ? 10
              : metric.target >= 250
                ? 5
                : 1;
        const value =
          countProgress >= 1
            ? metric.target
            : Math.round((metric.target * countProgress) / quantum) * quantum;
        const card = metricRefs.current[index];

        setMetricValue(index, value);
        card?.style.setProperty("--metric-opacity", `${0.13 + entryProgress * 0.87}`);
        card?.style.setProperty("--metric-blur", `${7 * (1 - entryProgress)}px`);
        card?.style.setProperty("--metric-shift", `${2.2 * (1 - entryProgress)}rem`);
      });
    };

    const startMetricSequence = (target: 0 | 1) => {
      if (metricAnimationTarget === target && metricFrame) return;
      if (metricTimeline === target) {
        metricAnimationTarget = target;
        return;
      }

      if (metricFrame) window.cancelAnimationFrame(metricFrame);
      metricAnimationFrom = metricTimeline;
      metricAnimationTarget = target;
      metricAnimationStart = performance.now();
      const duration = 1050 * Math.abs(metricAnimationTarget - metricAnimationFrom);

      const animate = (time: number) => {
        const rawProgress = clamp((time - metricAnimationStart) / Math.max(1, duration));
        const easedProgress = rawProgress * rawProgress * (3 - 2 * rawProgress);
        metricTimeline =
          metricAnimationFrom +
          (metricAnimationTarget - metricAnimationFrom) * easedProgress;
        renderMetrics(metricTimeline);

        if (rawProgress < 1) {
          metricFrame = window.requestAnimationFrame(animate);
        } else {
          metricTimeline = metricAnimationTarget;
          metricFrame = 0;
        }
      };

      metricFrame = window.requestAnimationFrame(animate);
    };

    const renderProgress = () => {
      frame = 0;

      if (reducedMotion.matches || shortViewport.matches) {
        renderFinalState();
        return;
      }

      const bounds = section.getBoundingClientRect();
      const distance = Math.max(1, section.offsetHeight - window.innerHeight);
      const progress = clamp(-bounds.top / distance);
      const titleProgress = easeOut(range(progress, 0, 0.13));
      const titleBlur = narrowScreen.matches ? 4 : 7;

      if (!metricsInitialized) {
        metricTimeline = progress > 0.38 ? 1 : 0;
        metricAnimationTarget = metricTimeline;
        renderMetrics(metricTimeline);
        metricsInitialized = true;
      }

      section.style.setProperty(
        "--profile-title-opacity",
        `${0.3 + titleProgress * 0.7}`,
      );
      section.style.setProperty(
        "--profile-title-blur",
        `${titleBlur * (1 - titleProgress)}px`,
      );
      section.style.setProperty(
        "--profile-title-y",
        `${1.25 * (1 - titleProgress)}rem`,
      );
      statementLineRefs.current.forEach((line, index) => {
        const lineProgress = easeOut(
          range(progress, 0.24 + index * 0.05, 0.35 + index * 0.05),
        );
        line?.style.setProperty("--line-opacity", `${lineProgress}`);
        line?.style.setProperty("--line-y", `${105 * (1 - lineProgress)}%`);
      });

      const summaryProgress = easeOut(range(progress, 0.58, 0.76));
      section.style.setProperty(
        "--profile-summary-opacity",
        `${0.38 + summaryProgress * 0.62}`,
      );
      section.style.setProperty(
        "--profile-summary-blur",
        `${3 * (1 - summaryProgress)}px`,
      );
      section.style.setProperty(
        "--profile-summary-y",
        `${0.85 * (1 - summaryProgress)}rem`,
      );
    };

    const requestRender = () => {
      if (frame) return;
      frame = window.requestAnimationFrame(renderProgress);
    };

    const handleScroll = () => {
      const currentScrollY = window.scrollY;
      const direction = Math.sign(currentScrollY - lastScrollY);
      lastScrollY = currentScrollY;

      if (!reducedMotion.matches && !shortViewport.matches && direction !== 0) {
        const bounds = section.getBoundingClientRect();
        const distance = Math.max(1, section.offsetHeight - window.innerHeight);
        const progress = clamp(-bounds.top / distance);

        if (direction > 0 && progress > 0.002 && progress < 1) {
          startMetricSequence(1);
        } else if (direction < 0 && progress <= 0.38 && bounds.bottom > 0) {
          startMetricSequence(0);
        }
      }

      requestRender();
    };

    renderProgress();
    window.addEventListener("scroll", handleScroll, { passive: true });
    window.addEventListener("resize", requestRender);
    reducedMotion.addEventListener("change", requestRender);
    narrowScreen.addEventListener("change", requestRender);
    shortViewport.addEventListener("change", requestRender);

    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      if (metricFrame) window.cancelAnimationFrame(metricFrame);
      window.removeEventListener("scroll", handleScroll);
      window.removeEventListener("resize", requestRender);
      reducedMotion.removeEventListener("change", requestRender);
      narrowScreen.removeEventListener("change", requestRender);
      shortViewport.removeEventListener("change", requestRender);
    };
  }, []);

  return (
    <section
      ref={sectionRef}
      className="profile-story"
      id="profile"
      aria-labelledby="profile-title"
    >
      <div className="profile-story-stage">
        <div className="profile-story-frame">
          <div className="section-label profile-story-label">
            <span>/ профессиональный профиль /</span>
            <span>01</span>
          </div>

          <h2 className="profile-story-title" id="profile-title">
            От замысла — к команде,
            <br />
            партнёрствам и масштабу.
          </h2>

          <div className="profile-story-metrics-block">
            <div className="profile-story-metrics-viewport">
              <ol className="profile-story-metrics" aria-label="Масштаб деятельности">
                {profileMetrics.map((metric, index) => {
                  const finalValue = formatMetric(metric.target, metric.suffix);

                  return (
                    <li
                      className="profile-story-metric"
                      key={`${metric.target}-${metric.label}`}
                      ref={(node) => {
                        metricRefs.current[index] = node;
                      }}
                      aria-label={`${finalValue} ${metric.label}`}
                    >
                      <strong aria-hidden="true">
                        <span
                          ref={(node) => {
                            metricNumberRefs.current[index] = node;
                          }}
                        >
                          {finalValue}
                        </span>
                      </strong>
                      <span className="profile-story-metric-label" aria-hidden="true">
                        {metric.label}
                      </span>
                    </li>
                  );
                })}
              </ol>
            </div>
          </div>

          <p className="profile-story-statement">
            {statementLines.map((line, index) => (
              <span className="profile-story-statement-mask" key={line}>
                <span
                  className="profile-story-statement-line"
                  ref={(node) => {
                    statementLineRefs.current[index] = node;
                  }}
                >
                  {line}
                </span>
              </span>
            ))}
          </p>

          <p className="profile-story-summary">
            <span>Опыт полного цикла.</span>
            Концепция, стратегия, команда, партнёрская экосистема, взаимодействие
            <br className="profile-story-summary-break" /> с органами власти и
            экспертным сообществом, масштабирование.
          </p>
        </div>
      </div>
    </section>
  );
}

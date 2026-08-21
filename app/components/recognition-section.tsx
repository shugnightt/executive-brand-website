"use client";

import { useEffect, useRef } from "react";

const awards: readonly {
  year: string;
  title: string;
  detail?: string;
}[] = [
  {
    year: "2012",
    title: "Победитель конкурса «Город неравнодушных»",
  },
  {
    year: "2019",
    title: "Благодарность Департамента труда и социальной защиты населения Москвы",
    detail: "За особый вклад в организацию работы с детьми-сиротами.",
  },
  {
    year: "2021",
    title: "Победитель конкурса «Призвание»",
  },
  {
    year: "2023",
    title: "Победитель конкурса «Наставники»",
  },
] as const;

type CurvePoint = {
  x: number;
  y: number;
};

const desktopCurveNodes: readonly CurvePoint[] = [
  { x: 600, y: 0 },
  { x: 360, y: 336 },
  { x: 840, y: 809 },
  { x: 360, y: 1281 },
  { x: 840, y: 1754 },
  { x: 600, y: 2037 },
];

const mobileCurveNodes: readonly CurvePoint[] = [
  { x: 500, y: 0 },
  { x: 380, y: 330 },
  { x: 620, y: 770 },
  { x: 380, y: 1210 },
  { x: 620, y: 1650 },
  { x: 500, y: 2090 },
];

const desktopCurvePath =
  "M600 0 C600 120 430 210 360 336 C260 510 620 650 840 809 C1000 930 690 1120 360 1281 C190 1380 540 1620 840 1754 C990 1835 780 1995 600 2037";
const mobileCurvePath =
  "M500 0 C500 110 425 230 380 330 C310 470 520 620 620 770 C730 930 515 1080 380 1210 C270 1330 510 1490 620 1650 C730 1800 585 1990 500 2090";

const desktopCardProgresses = desktopCurveNodes.slice(1, -1).map(
  (point) => point.y / 2100,
);
const mobileCardProgresses = mobileCurveNodes.slice(1, -1).map(
  (point) => point.y / 2200,
);

export function RecognitionSection() {
  const sectionRef = useRef<HTMLElement>(null);
  const mapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const section = sectionRef.current;
    const map = mapRef.current;
    if (!section || !map) return;

    let animationFrame = 0;
    const awardNodes = Array.from(
      section.querySelectorAll<HTMLElement>(".recognition-story-award"),
    );
    const finalNode = section.querySelector<HTMLElement>(".recognition-story-final");
    const originNode = section.querySelector<HTMLElement>(".recognition-story-origin");
    const runnerNode = section.querySelector<HTMLElement>(".recognition-story-runner");
    const paths = Array.from(
      section.querySelectorAll<SVGPathElement>(".recognition-story-paths path"),
    );
    const pathMetrics = paths.map((path) => {
      const length = Math.max(path.getTotalLength(), 1);
      path.setAttribute("stroke-dasharray", "1");
      path.setAttribute("stroke-dashoffset", "1");
      const curveNodesForPath = path.ownerSVGElement?.classList.contains(
        "recognition-story-curves-mobile",
      )
        ? mobileCurveNodes
        : desktopCurveNodes;
      const nodeLengthRatios = curveNodesForPath.slice(1, -1).map((target) => {
        const sampleCount = 220;
        const sampleStep = length / sampleCount;
        let closestLength = 0;
        let closestDistance = Number.POSITIVE_INFINITY;
        const distanceAt = (distance: number) => {
          const point = path.getPointAtLength(distance);
          return Math.hypot(point.x - target.x, point.y - target.y);
        };

        for (let sample = 0; sample <= sampleCount; sample += 1) {
          const sampledLength = sample * sampleStep;
          const sampledDistance = distanceAt(sampledLength);
          if (sampledDistance >= closestDistance) continue;
          closestDistance = sampledDistance;
          closestLength = sampledLength;
        }

        let start = Math.max(0, closestLength - sampleStep);
        let end = Math.min(length, closestLength + sampleStep);
        for (let iteration = 0; iteration < 18; iteration += 1) {
          const firstThird = start + (end - start) / 3;
          const secondThird = end - (end - start) / 3;
          if (distanceAt(firstThird) <= distanceAt(secondThird)) {
            end = secondThird;
          } else {
            start = firstThird;
          }
        }

        return ((start + end) / 2) / length;
      });
      const viewBox = path.ownerSVGElement?.viewBox.baseVal;
      return {
        path,
        length,
        nodeLengthRatios,
        viewBoxWidth: viewBox?.width ?? 1,
        viewBoxHeight: viewBox?.height ?? 1,
      };
    });
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const compactLayout = window.matchMedia("(max-width: 48rem)");
    const smoothstep = (start: number, end: number, value: number) => {
      const normalized = Math.min(1, Math.max(0, (value - start) / (end - start)));
      return normalized * normalized * (3 - 2 * normalized);
    };
    const interpolateStops = (
      value: number,
      inputStops: readonly number[],
      outputStops: readonly number[],
    ) => {
      if (value <= inputStops[0]) return outputStops[0];

      for (let index = 1; index < inputStops.length; index += 1) {
        if (value > inputStops[index]) continue;
        const segmentProgress =
          (value - inputStops[index - 1]) /
          Math.max(inputStops[index] - inputStops[index - 1], 0.0001);
        return (
          outputStops[index - 1] +
          (outputStops[index] - outputStops[index - 1]) * segmentProgress
        );
      }

      return outputStops[outputStops.length - 1];
    };
    const getLayout = () => {
      const isCompact = compactLayout.matches;
      return {
        activePathIndex: isCompact ? 1 : 0,
        cardProgresses: isCompact
          ? mobileCardProgresses
          : desktopCardProgresses,
        finalProgress: isCompact
          ? mobileCurveNodes.at(-1)!.y / 2200
          : desktopCurveNodes.at(-1)!.y / 2100,
      };
    };
    const getMilestoneScrollStops = () => {
      const layout = getLayout();
      const viewportHeight = window.innerHeight;
      const sectionTop = section.getBoundingClientRect().top + window.scrollY;
      const mapRect = map.getBoundingClientRect();
      const mapTop = mapRect.top + window.scrollY;
      const maxScroll = Math.max(
        0,
        document.documentElement.scrollHeight - viewportHeight,
      );
      const rawStops = [
        sectionTop,
        ...layout.cardProgresses.map(
          (point) => mapTop + mapRect.height * point - viewportHeight * 0.52,
        ),
        mapTop + mapRect.height * layout.finalProgress - viewportHeight * 0.34,
      ];

      return rawStops.reduce<number[]>((stops, stop) => {
        const previous = stops.at(-1) ?? 0;
        stops.push(
          Math.min(maxScroll, Math.max(stops.length === 0 ? 0 : previous + 1, stop)),
        );
        return stops;
      }, []);
    };

    const update = () => {
      animationFrame = 0;

      if (reducedMotion.matches) {
        paths.forEach((path) => {
          path.setAttribute("stroke-dashoffset", "0");
        });
        awardNodes.forEach((node) => {
          node.style.setProperty("--node-reveal", "1");
          node.style.setProperty("--node-shift-x", "0px");
          node.style.setProperty("--node-shift-y", "0px");
        });
        finalNode?.style.setProperty("--final-reveal", "1");
        finalNode?.style.setProperty("--final-shift", "0px");
        originNode?.style.setProperty("--origin-reveal", "1");
        runnerNode?.style.setProperty("--runner-opacity", "0");
        return;
      }

      const mapRect = map.getBoundingClientRect();
      const viewportHeight = window.innerHeight;
      const layout = getLayout();
      const milestoneScrollStops = getMilestoneScrollStops();
      const routeProgresses = pathMetrics.map((metric) =>
        interpolateStops(
          window.scrollY,
          milestoneScrollStops,
          [0, ...metric.nodeLengthRatios, 1],
        ),
      );

      paths.forEach((path, index) => {
        const localProgress = routeProgresses[index];
        path.setAttribute("stroke-dashoffset", String(1 - localProgress));
      });

      awardNodes.forEach((node, index) => {
        const nodeScreenY =
          mapRect.top + mapRect.height * layout.cardProgresses[index];
        const reveal = 1 - smoothstep(
          viewportHeight * 0.64,
          viewportHeight * 0.91,
          nodeScreenY,
        );
        const isCompact = compactLayout.matches;
        const verticalShift = (1 - reveal) * (isCompact ? 20 : 28);
        const scale = 0.985 + reveal * 0.015;

        node.style.setProperty("--node-reveal", reveal.toFixed(4));
        node.style.setProperty("--node-shift-x", "0px");
        node.style.setProperty("--node-shift-y", `${verticalShift.toFixed(2)}px`);
        node.style.setProperty("--node-scale", scale.toFixed(4));
      });

      const finalScreenY =
        mapRect.top + mapRect.height * layout.finalProgress;
      const finalReveal = 1 - smoothstep(
        viewportHeight * 0.56,
        viewportHeight * 0.9,
        finalScreenY,
      );
      finalNode?.style.setProperty("--final-reveal", finalReveal.toFixed(4));
      finalNode?.style.setProperty(
        "--final-shift",
        `${((1 - finalReveal) * 32).toFixed(2)}px`,
      );

      const activeMetric = pathMetrics[layout.activePathIndex] ?? pathMetrics[0];
      const activeProgress = routeProgresses[layout.activePathIndex] ?? 0;
      const originReveal = 1 - smoothstep(0.01, 0.055, activeProgress);
      originNode?.style.setProperty("--origin-reveal", originReveal.toFixed(4));

      if (runnerNode && activeMetric) {
        const point = activeMetric.path.getPointAtLength(
          activeMetric.length * activeProgress,
        );
        runnerNode.style.setProperty(
          "--runner-x",
          `${(point.x / activeMetric.viewBoxWidth) * 100}%`,
        );
        runnerNode.style.setProperty(
          "--runner-y",
          `${(point.y / activeMetric.viewBoxHeight) * 100}%`,
        );
        runnerNode.style.setProperty(
          "--runner-opacity",
          mapRect.bottom > 0 && mapRect.top < viewportHeight ? "1" : "0",
        );
      }
    };

    const requestUpdate = () => {
      if (animationFrame) return;
      animationFrame = window.requestAnimationFrame(update);
    };
    const handleResize = () => requestUpdate();

    window.addEventListener("scroll", requestUpdate, { passive: true });
    window.addEventListener("resize", handleResize);
    reducedMotion.addEventListener("change", requestUpdate);
    compactLayout.addEventListener("change", handleResize);
    update();

    return () => {
      window.removeEventListener("scroll", requestUpdate);
      window.removeEventListener("resize", handleResize);
      reducedMotion.removeEventListener("change", requestUpdate);
      compactLayout.removeEventListener("change", handleResize);
      if (animationFrame) window.cancelAnimationFrame(animationFrame);
    };
  }, []);

  return (
    <section
      className="recognition-story"
      id="recognition"
      aria-labelledby="recognition-title"
      ref={sectionRef}
    >
      <div className="section-label recognition-story-label">
        <span>общественное признание и награды</span>
        <span>06</span>
      </div>

      <header className="recognition-story-heading">
        <p className="eyebrow">Годы последовательной работы</p>
        <h2 id="recognition-title">
          <span>Работа, которая</span>
          <span>получила признание</span>
        </h2>
      </header>

      <div className="recognition-story-map" ref={mapRef}>
        <svg
          className="recognition-story-curves recognition-story-curves-desktop"
          viewBox="0 0 1200 2100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <g className="recognition-story-paths">
            <path
              pathLength="1"
              strokeDasharray="1"
              strokeDashoffset="1"
              d={desktopCurvePath}
            />
          </g>
        </svg>

        <svg
          className="recognition-story-curves recognition-story-curves-mobile"
          viewBox="0 0 1000 2200"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <g className="recognition-story-paths">
            <path
              pathLength="1"
              strokeDasharray="1"
              strokeDashoffset="1"
              d={mobileCurvePath}
            />
          </g>
        </svg>

        <span className="recognition-story-origin" aria-hidden="true" />
        <span className="recognition-story-runner" aria-hidden="true" />

        <ol className="recognition-story-awards" aria-label="Награды и благодарности">
          {awards.map((award, index) => (
            <li className={`recognition-story-award recognition-story-award-${index + 1}`} key={award.year}>
              <article>
                <p>Общественное признание</p>
                <span>{award.year}</span>
                <h3>{award.title}</h3>
                {award.detail && <p className="recognition-story-award-detail">{award.detail}</p>}
              </article>
            </li>
          ))}
        </ol>

        <div className="recognition-story-final">
          <span className="recognition-story-final-mark" aria-hidden="true" />
          <div>
            <h3>Благодарственные письма и грамоты</h3>
            <p>
              От детских домов, школ, кадетских корпусов, образовательных и социальных
              организаций и органов социальной политики.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

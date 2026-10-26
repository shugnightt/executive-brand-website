"use client";

import { type CSSProperties, useEffect, useRef } from "react";

const awards: readonly {
  year: string;
  title: string;
  detail?: string;
}[] = [
  {
    year: "1999-2005",
    title: "Генеральный директор компании «Тур XXI века»",
    detail: "Управление туристической компанией, развитие международных партнёрств, переговоры с зарубежными партнёрами и организация международных программ.",
  },
  {
    year: "2013-н.в.",
    title: "Председатель правления ЦДПВМ «Подросток»",
    detail: "Создание и развитие комплексной системы поддержки подростков и молодёжи, объединяющей социальные, образовательные, патриотические, профориентационные и наставнические проекты. Особое направление: работа с детьми-сиротами, приёмными семьями, профилактика безнадзорности и правонарушений.",
  },
  {
    year: "2014",
    title: "Полномочный представитель сербской компании в РФ",
    detail: "Представительство интересов компании на территории РФ.",
  },
  {
    year: "2017-н.в.",
    title: "Экспертная деятельность в Государственной Думе РФ",
  },
  {
    year: "2019",
    title: "Благодарность от Департамент труда и социальной защиты населения города Москвы.",
    detail: "Награждение за вклад в социальную деятельность и реализацию общественно значимых проектов.",
  },
  {
    year: "2021",
    title: "Победитель конкурса Комитета общественных связей и молодежной политики Правительства г. Москвы «Город неравнодушных. Призвание.»",
  },
  {
    year: "2023",
    title: "Победитель конкурса Комитета общественных связей и молодежной политики Правительства г. Москвы «Город неравнодушных. Наставники.»",
  },
  {
    year: "2024",
    title: "Экспертная деятельность в Минстрое РФ",
    detail: "Эксперт Комиссии по регулированию жилищных вопросов детей-сирот и лиц из их числа Общественного совета при Министерстве строительства и жилищно-коммунального хозяйства Российской Федерации."
  },
  {
    year: "2025",
    title: "Автор «Профилактика 5.0»",
    detail: "Автор партнерской модели ранней поддержки подростков."
  },
  {
    year: "2026",
    title: "Автор проекта «AI-симулятора жизненных стратегий»",
    detail: "Инструмент ранней поддержки, самоопределения и развития потенциала молодёжи."
  },
  {
    year: "2026",
    title: "Автор проекта «Human Capital»",
    detail: "Формирование авторской системы развития человеческого потенциала подростков: ретроспективный анализ 13-летней социально-образовательной практики."
  },
] as const;

type CurvePoint = {
  x: number;
  y: number;
};

type CurveLayout = {
  width: number;
  height: number;
  finalProgress: number;
  nodes: readonly CurvePoint[];
  awardNodes: readonly CurvePoint[];
  cardProgresses: readonly number[];
  path: string;
};

function createCurvePath(nodes: readonly CurvePoint[]) {
  return nodes.slice(1).reduce((path, current, index) => {
    const previous = nodes[index];
    const verticalDistance = current.y - previous.y;
    const handle = verticalDistance * 0.42;
    return `${path} C${previous.x} ${previous.y + handle} ${current.x} ${
      current.y - handle
    } ${current.x} ${current.y}`;
  }, `M${nodes[0].x} ${nodes[0].y}`);
}

function createCurveLayout({
  width,
  centerX,
  leftX,
  rightX,
  step,
  tail,
}: {
  width: number;
  centerX: number;
  leftX: number;
  rightX: number;
  step: number;
  tail: number;
}): CurveLayout {
  const awardNodes = awards.map((_, index) => ({
    x: index % 2 === 0 ? leftX : rightX,
    y: step * (index + 1),
  }));
  const finalY = step * (awards.length + 1);
  const height = finalY + tail;
  const finalProgress = finalY / height;
  const nodes = [
    { x: centerX, y: 0 },
    ...awardNodes,
    { x: centerX, y: finalY },
  ];

  return {
    width,
    height,
    finalProgress,
    nodes,
    awardNodes,
    cardProgresses: awardNodes.map((point) => point.y / height),
    path: createCurvePath(nodes),
  };
}

const desktopCurveLayout = createCurveLayout({
  width: 1200,
  centerX: 600,
  leftX: 360,
  rightX: 840,
  step: 420,
  tail: 150,
});

const mobileCurveLayout = createCurveLayout({
  width: 1000,
  centerX: 500,
  leftX: 380,
  rightX: 620,
  step: 400,
  tail: 160,
});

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
        ? mobileCurveLayout.nodes
        : desktopCurveLayout.nodes;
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
      const curveLayout = isCompact ? mobileCurveLayout : desktopCurveLayout;
      return {
        activePathIndex: isCompact ? 1 : 0,
        cardProgresses: curveLayout.cardProgresses,
        finalProgress: curveLayout.finalProgress,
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

      <div
        className="recognition-story-map"
        ref={mapRef}
        style={
          {
            "--recognition-map-height-desktop": `calc(${(awards.length + 1) * 34}rem + clamp(10rem, 14svh, 14rem))`,
            "--recognition-map-height-mobile": `calc(${(awards.length + 1) * 29}rem + clamp(9rem, 12svh, 12rem))`,
            "--recognition-final-y-desktop": `${desktopCurveLayout.finalProgress * 100}%`,
            "--recognition-final-y-mobile": `${mobileCurveLayout.finalProgress * 100}%`,
          } as CSSProperties
        }
      >
        <svg
          className="recognition-story-curves recognition-story-curves-desktop"
          viewBox={`0 0 ${desktopCurveLayout.width} ${desktopCurveLayout.height}`}
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <g className="recognition-story-paths">
            <path
              pathLength="1"
              strokeDasharray="1"
              strokeDashoffset="1"
              d={desktopCurveLayout.path}
            />
          </g>
        </svg>

        <svg
          className="recognition-story-curves recognition-story-curves-mobile"
          viewBox={`0 0 ${mobileCurveLayout.width} ${mobileCurveLayout.height}`}
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <g className="recognition-story-paths">
            <path
              pathLength="1"
              strokeDasharray="1"
              strokeDashoffset="1"
              d={mobileCurveLayout.path}
            />
          </g>
        </svg>

        <span className="recognition-story-origin" aria-hidden="true" />
        <span className="recognition-story-runner" aria-hidden="true" />

        <ol className="recognition-story-awards" aria-label="Награды и благодарности">
          {awards.map((award, index) => (
            <li
              className="recognition-story-award"
              key={`${award.year}-${index}`}
              style={
                {
                  "--award-y-desktop": `${
                    desktopCurveLayout.cardProgresses[index] * 100
                  }%`,
                  "--award-y-mobile": `${mobileCurveLayout.cardProgresses[index] * 100}%`,
                } as CSSProperties
              }
            >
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

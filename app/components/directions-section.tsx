"use client";

import { type CSSProperties, useState } from "react";

const directions = [
  {
    number: "01",
    title: "Стратегия и развитие",
    text: "От концепции — к работающей системе: стратегия, команда, запуск и масштабирование проектов.",
  },
  {
    number: "02",
    title: "Человеческий капитал",
    text: "Молодёжная политика, наставничество и AI-инструменты — для осознанного выбора и развития потенциала.",
  },
  {
    number: "03",
    title: "ESG и социальное воздействие",
    text: "Социальные инвестиции и устойчивые программы, объединяющие образование, экологию и ответственность бизнеса.",
  },
  {
    number: "04",
    title: "Партнёрские экосистемы",
    text: "GR и кооперация государства, образования, бизнеса, НКО и экспертов для реализации сложных проектов.",
  },
];

type StackStyle = CSSProperties & {
  "--stack-x": number;
  "--stack-distance": number;
  "--stack-depth": number;
  "--stack-y": number;
  "--stack-scale": number;
  "--mobile-rank": number;
};

export function DirectionsSection() {
  const [activeDirection, setActiveDirection] = useState<number | null>(null);

  return (
    <section
      className="focuses-section horizontal-panel"
      id="directions"
      aria-labelledby="directions-title"
    >
      <div className="focuses-frame">
        <div className="section-label focuses-label">
          <span>направления работы</span>
          <span>02</span>
        </div>

        <h2 className="focuses-title" id="directions-title">
          Одна система развития
        </h2>

        <div className="focus-stack-stage">
          <ul className="focus-stack" aria-label="Направления работы">
            {directions.map((direction, index) => {
              const initialOffset = index - (directions.length - 1) / 2;
              const relativeOffset =
                activeDirection === null
                  ? initialOffset
                  : index === activeDirection
                    ? 0
                    : index < activeDirection
                      ? -(activeDirection - index)
                      : index - activeDirection;
              const stackOffset = relativeOffset;
              const distance =
                activeDirection === null ? 0 : Math.abs(relativeOffset);
              const isActive = activeDirection === index;
              const mobileRank =
                activeDirection === null
                  ? index
                  : isActive
                    ? directions.length - 1
                    : index < activeDirection
                      ? index
                      : index - 1;

              return (
                <li
                  className={`focus-card-shell ${isActive ? "is-active" : ""}`}
                  key={direction.number}
                  style={
                    {
                      "--stack-x": stackOffset,
                      "--stack-distance": distance,
                      "--stack-depth":
                        activeDirection === null ? index * 0.35 : distance * -2.6,
                      "--stack-y": activeDirection === null ? 0 : distance * 0.3,
                      "--stack-scale":
                        activeDirection === null ? 1 : 1 - distance * 0.03,
                      "--mobile-rank": mobileRank,
                      zIndex: isActive ? 20 : mobileRank + 1,
                    } as StackStyle
                  }
                >
                  <button
                    className="focus-card"
                    type="button"
                    aria-pressed={isActive}
                    onClick={() =>
                      setActiveDirection((current) =>
                        current === index ? null : index,
                      )
                    }
                  >
                    <span className="focus-card-number" aria-hidden="true">
                      {direction.number}
                    </span>
                    <div className="focus-card-copy">
                      <h3>{direction.title}</h3>
                      <p>{direction.text}</p>
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>

        <p className="focuses-caption">
          Четыре взаимосвязанных фокуса как единая проектная архитектура
        </p>
      </div>
    </section>
  );
}

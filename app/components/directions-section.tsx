"use client";

import { type CSSProperties, useEffect, useRef } from "react";

const directions = [
  {
    number: "01",
    title: "Стратегия и развитие",
    text: "Управление организациями и проектами, запуск новых направлений с нуля и масштабирование инициатив.",
  },
  {
    number: "02",
    title: "Человеческий капитал",
    text: "Молодёжная политика, наставничество, образовательные инновации, профориентация и AI-проекты.",
  },
  {
    number: "03",
    title: "ESG и социальное воздействие",
    text: "Устойчивое развитие, социальные инвестиции и программы, соединяющие ответственность, образование и экологию.",
  },
  {
    number: "04",
    title: "Партнёрские экосистемы",
    text: "GR и взаимодействие с государством, образованием, бизнесом, НКО, экспертами и волонтёрами.",
  },
];

export function DirectionsSection() {
  const sectionRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const revealItems = Array.from(
      section.querySelectorAll<HTMLElement>("[data-direction-reveal]"),
    );
    let observer: IntersectionObserver | null = null;

    const setupMotion = () => {
      observer?.disconnect();

      if (reducedMotion.matches || typeof IntersectionObserver === "undefined") {
        section.dataset.motion = "off";
        revealItems.forEach((item) => {
          item.dataset.visible = "true";
        });
        return;
      }

      section.dataset.motion = "on";
      revealItems.forEach((item) => {
        item.dataset.visible = "false";
      });

      observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              (entry.target as HTMLElement).dataset.visible = "true";
            }
          });
        },
        {
          rootMargin: "0px 0px -8% 0px",
          threshold: 0.16,
        },
      );

      revealItems.forEach((item) => observer?.observe(item));
    };

    setupMotion();
    reducedMotion.addEventListener("change", setupMotion);

    return () => {
      observer?.disconnect();
      reducedMotion.removeEventListener("change", setupMotion);
    };
  }, []);

  return (
    <section
      ref={sectionRef}
      className="directions section"
      id="directions"
      aria-labelledby="directions-title"
    >
      <div className="section-label directions-label">
        <span>/ направления работы /</span>
        <span>02</span>
      </div>

      <div className="directions-intro" data-direction-reveal>
        <p className="eyebrow directions-kicker">Четыре взаимосвязанных фокуса</p>
        <h2 id="directions-title">Одна система развития.</h2>
        <p className="directions-summary">
          Стратегия, человеческий капитал, социальное воздействие и партнёрства работают
          как единая проектная архитектура.
        </p>
      </div>

      <div className="direction-grid">
        {directions.map((direction, index) => (
          <article
            className={`direction-card card-${index + 1} ${index < 2 ? "from-left" : "from-right"}`}
            key={direction.number}
            data-direction-reveal
            style={{ "--direction-delay": `${(index % 2) * 90}ms` } as CSSProperties}
          >
            <div className="direction-card-heading">
              <span className="direction-card-number">{direction.number}</span>
              <h3>{direction.title}</h3>
            </div>
            <p>{direction.text}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

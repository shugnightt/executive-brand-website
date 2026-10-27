"use client";

import { type CSSProperties, useEffect, useRef, useState } from "react";

type ProjectMediaSource = {
  desktop: string;
  mobile?: string;
  alt: string;
};

type ProjectKey = "ai" | "fantasy" | "generations" | "composers" | "ramonas";

export type ProjectMediaMap = Partial<Record<ProjectKey, ProjectMediaSource>>;

type Project = {
  key: ProjectKey;
  title: string;
  field: string;
  role: string;
  summary: string;
  mediaLabel: string;
};

const projects: Project[] = [
  {
    key: "ai",
    title: "AI-симулятор жизненных стратегий",
    field: "Образовательные технологии",
    role: "Автор и инициатор",
    summary:
      "Цифровой инструмент для самоопределения и выбора образовательной и профессиональной траектории.",
    mediaLabel: "Работа над проектом",
  },
  {
    key: "fantasy",
    title: "«Эра Фантастики»",
    field: "Наука, технологии и культура",
    role: "Инициатор и организатор",
    summary:
      "Культурно-образовательный проект, развивающий интерес подростков к будущему, инновациям, научному мышлению и современным профессиям.",
    mediaLabel: "Образовательная программа проекта",
  },
  {
    key: "generations",
    title: "«Единство поколений»",
    field: "Межпоколенческий проект",
    role: "Инициатор и организатор",
    summary:
      "Проект о сохранении исторической памяти, связи поколений и гражданской ответственности молодёжи.",
    mediaLabel: "Участники проекта",
  },
  {
    key: "composers",
    title: "«Композиторы детям»",
    field: "Культура и образование",
    role: "Соавтор и организатор",
    summary:
      "Концертные и образовательные программы, знакомящие детей с классическим музыкальным наследием.",
    mediaLabel: "Концертная программа",
  },
  {
    key: "ramonas",
    title: "Ramona’s Ex",
    field: "Социально-экологический проект",
    role: "Автор проекта",
    summary:
      "Объединяет upcycling, ESG и развитие творческих и предпринимательских навыков у подростков.",
    mediaLabel: "Предметы и участники проекта",
  },
];

export function ProjectsShowcase({ images = {} }: { images?: ProjectMediaMap }) {
  const [activeProject, setActiveProject] = useState<number | null>(null);
  const sectionRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const revealItems = Array.from(
      section.querySelectorAll<HTMLElement>("[data-project-reveal]"),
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
              observer?.unobserve(entry.target);
            }
          });
        },
        { rootMargin: "0px 0px -7% 0px", threshold: 0.12 },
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
      className="projects-showcase"
      id="projects"
      aria-labelledby="projects-title"
      data-motion="off"
    >
      <header className="projects-showcase-header" data-project-reveal>
        <div className="section-label projects-showcase-meta">
          <p className="projects-showcase-kicker">Авторские и стратегические проекты</p>
          <span className="projects-showcase-number" aria-hidden="true">
            04
          </span>
        </div>
        <h2 id="projects-title">Проекты</h2>
        <p className="projects-showcase-intro">
          Избранные инициативы на стыке образования, технологий, культуры и социального
          воздействия.
        </p>
      </header>

      <div
        className="projects-showcase-list"
        onPointerLeave={(event) => {
          const desktopPointer = window.matchMedia(
            "(min-width: 68.01rem) and (hover: hover) and (pointer: fine)",
          );

          if (
            desktopPointer.matches &&
            (event.pointerType === "mouse" || event.pointerType === "pen")
          ) {
            setActiveProject(null);
          }
        }}
      >
        {projects.map((project, index) => {
          const isActive = activeProject === index;
          const image = images[project.key];
          const bodyId = `project-body-${project.key}`;

          return (
            <article
              className={`project-showcase-card ${isActive ? "is-active" : ""}`}
              key={project.key}
              data-project={project.key}
              data-project-reveal
              data-visible="true"
              style={{ "--project-delay": `${index * 85}ms` } as CSSProperties}
              onPointerEnter={(event) => {
                const desktopPointer = window.matchMedia(
                  "(min-width: 68.01rem) and (hover: hover) and (pointer: fine)",
                );

                if (
                  desktopPointer.matches &&
                  (event.pointerType === "mouse" || event.pointerType === "pen")
                ) {
                  setActiveProject(index);
                }
              }}
            >
              <button
                className="project-showcase-trigger"
                type="button"
                aria-expanded={isActive}
                aria-controls={bodyId}
                onClick={() =>
                  setActiveProject((current) => (current === index ? null : index))
                }
              >
                <span className="project-showcase-field">{project.field}</span>
                <span className="project-showcase-title">{project.title}</span>
                <span className="project-showcase-toggle" aria-hidden="true" />
              </button>

              <div
                className="project-showcase-reveal"
                id={bodyId}
                aria-hidden={!isActive}
              >
                <div className="project-showcase-body">
                  <figure
                    className={`project-showcase-media ${image ? "has-image" : "is-placeholder"}`}
                    aria-label={image?.alt ?? `Место для фотографии: ${project.mediaLabel}`}
                  >
                    {image ? (
                      <picture>
                        {image.mobile ? (
                          <source media="(max-width: 48rem)" srcSet={image.mobile} />
                        ) : null}
                        <img src={image.desktop} alt={image.alt} loading="lazy" decoding="async" />
                      </picture>
                    ) : (
                      <div className="project-showcase-placeholder" aria-hidden="true">
                        <span>Фотография проекта</span>
                        <p>{project.mediaLabel}</p>
                      </div>
                    )}
                  </figure>

                  <div className="project-showcase-copy">
                    <p className="project-showcase-role">{project.role}</p>
                    <p className="project-showcase-summary">{project.summary}</p>
                  </div>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}

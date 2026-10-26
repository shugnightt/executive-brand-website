"use client";

import { useState } from "react";

const achievements = [
  {
    number: "01",
    title: "Система поддержки",
    text: "Создана комплексная система наставничества, воспитания и поддержки детей и молодёжи.",
  },
  {
    number: "02",
    title: "Ранняя профилактика",
    text: "Разработана модель ранней поддержки через вовлечение подростков в образовательную, творческую и общественно значимую среду.",
  },
  {
    number: "03",
    title: "Партнёрское сообщество",
    text: "Объединены образовательные, социальные и культурные учреждения, педагоги, психологи и эксперты.",
  },
];

const workDirections = [
  "Разработка стратегии развития организации",
  "Управление социальными, образовательными и культурными проектами",
  "Формирование команд специалистов, экспертов и волонтёров",
  "Развитие партнёрств с государством, образовательными учреждениями, бизнесом и НКО",
];

export function ExperienceSection() {
  const [activeMobileCard, setActiveMobileCard] = useState(0);

  return (
    <section
      className="experience-story horizontal-panel"
      id="experience"
      aria-labelledby="experience-title"
    >
      <div className="experience-story-frame">
        <div className="section-label experience-story-label">
          <span>профессиональный опыт</span>
          <span>03</span>
        </div>

        <header className="experience-story-header">
          <h2 id="experience-title">
            <span className="experience-story-title-wide">13+ лет системной</span>
            <span className="experience-story-title-wide">работы с молодёжью</span>
            <span className="experience-story-title-compact">Системная работа</span>
            <span className="experience-story-title-compact">с молодёжью</span>
          </h2>
          <p className="experience-story-period">
            <span>Москва</span>
            <span>
              <time dateTime="2013">2013</time> — настоящее время
            </span>
          </p>
        </header>

        <div className="experience-story-stage">
          <article
            className={`experience-role-card ${
              activeMobileCard === 0 ? "is-mobile-active" : ""
            }`}
            aria-labelledby="experience-role-title"
            data-experience-role
          >
            <div className="experience-role-title">
              <h3 id="experience-role-title">
                <span className="experience-sr-only">
                  Центр духовного и патриотического воспитания молодёжи «Подросток»
                </span>
                <span className="experience-role-name-wide" aria-hidden="true">
                  Центр духовного и
                </span>
                <span className="experience-role-name-wide" aria-hidden="true">
                  патриотического
                </span>
                <span className="experience-role-name-wide" aria-hidden="true">
                  воспитания молодёжи
                </span>
                <span className="experience-role-name-wide" aria-hidden="true">
                  «Подросток»
                </span>
                <span className="experience-role-name-compact" aria-hidden="true">
                  Центр духовного и
                </span>
                <span className="experience-role-name-compact" aria-hidden="true">
                  патриотического воспитания
                </span>
                <span className="experience-role-name-compact" aria-hidden="true">
                  молодёжи «Подросток»
                </span>
              </h3>
            </div>

            <div className="experience-role-position">
              <p>Председатель Правления</p>
            </div>

            <div className="experience-role-copy">
              <p>
                Стратегическое руководство организацией, реализующей проекты в сфере
                воспитания, образования, наставничества, культуры, социальной адаптации
                и развития молодёжи.
              </p>
              <details>
                <summary>Основные направления работы</summary>
                <ul>
                  {workDirections.map((direction) => (
                    <li key={direction}>{direction}</li>
                  ))}
                </ul>
              </details>

              <div className="experience-role-directions-mobile">
                <p>Основные направления работы</p>
                <ul>
                  {workDirections.map((direction) => (
                    <li key={direction}>{direction}</li>
                  ))}
                </ul>
              </div>
            </div>
          </article>

          <ul
            className="experience-result-list"
            aria-label="Ключевые результаты"
          >
            {achievements.map((achievement, index) => (
              <li
                className={activeMobileCard === index + 1 ? "is-mobile-active" : ""}
                key={achievement.number}
              >
                <article className="experience-result-card">
                  <span aria-hidden="true">{achievement.number}</span>
                  <div>
                    <h3>{achievement.title}</h3>
                    <p>{achievement.text}</p>
                  </div>
                </article>
              </li>
            ))}
          </ul>

          <div
            className="experience-story-switcher"
            role="group"
            aria-label="Выбрать страницу профессионального опыта"
          >
            {["Центр", ...achievements.map((achievement) => achievement.number)].map(
              (label, index) => (
                <button
                  className={activeMobileCard === index ? "is-active" : ""}
                  type="button"
                  aria-label={
                    index === 0
                      ? "Показать основную роль"
                      : `Показать результат ${label}`
                  }
                  aria-pressed={activeMobileCard === index}
                  key={label}
                  onClick={() => setActiveMobileCard(index)}
                >
                  {label}
                </button>
              ),
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

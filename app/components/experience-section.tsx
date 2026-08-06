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

export function ExperienceSection() {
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
            <span>13+ лет системной</span>
            <span>работы с молодёжью.</span>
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
            className="experience-role-card"
            aria-labelledby="experience-role-title"
            data-experience-role
          >
            <div className="experience-role-title">
              <p>Председатель Правления</p>
              <h3 id="experience-role-title">
                <span className="experience-sr-only">
                  Центр духовного и патриотического воспитания молодёжи «Подросток»
                </span>
                <span aria-hidden="true">Центр духовного и</span>
                <span aria-hidden="true">патриотического</span>
                <span aria-hidden="true">воспитания молодёжи</span>
                <span aria-hidden="true">«Подросток»</span>
              </h3>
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
                  <li>Разработка стратегии развития организации</li>
                  <li>Управление социальными, образовательными и культурными проектами</li>
                  <li>Формирование команд специалистов, экспертов и волонтёров</li>
                  <li>Развитие партнёрств с государством, образованием, бизнесом и НКО</li>
                </ul>
              </details>
            </div>
          </article>

          <ul className="experience-result-list" aria-label="Ключевые результаты">
            {achievements.map((achievement) => (
              <li key={achievement.number}>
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
        </div>
      </div>
    </section>
  );
}

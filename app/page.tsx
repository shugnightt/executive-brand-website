"use client";

import { useEffect, useRef, useState } from "react";

type MediaSource = {
  desktop: string;
  mobile?: string;
  alt: string;
};

type Project = {
  code: string;
  title: string;
  role: string;
  description: string;
  points: string[];
  tone: string;
  mediaLabel: string;
  image?: MediaSource;
};

// All photography is connected here. The first version intentionally uses
// editorial placeholders until approved photographs are supplied.
const siteImages: {
  hero?: MediaSource;
  profile?: MediaSource;
  project01?: MediaSource;
  project02?: MediaSource;
  project03?: MediaSource;
  project04?: MediaSource;
  project05?: MediaSource;
  project06?: MediaSource;
} = {};

const metrics = [
  { value: "20+", label: "лет управленческого опыта" },
  { value: "13+", label: "лет во главе Центра «Подросток»" },
  { value: "10 000+", label: "участников проектов и мероприятий" },
  { value: "1 000+", label: "детей получили поддержку" },
  { value: "250+", label: "человек в волонтёрском активе" },
];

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

const projects: Project[] = [
  {
    code: "AI",
    title: "AI-симулятор жизненных стратегий подростков",
    role: "Автор и инициатор инновационного образовательного проекта",
    description:
      "Концепция цифрового инструмента нового поколения для самоопределения, профориентации и формирования индивидуальных образовательных и профессиональных траекторий.",
    points: [
      "Выявление потенциала личности",
      "Моделирование жизненных и профессиональных сценариев",
      "Помощь в осознанном выборе будущего",
    ],
    tone: "signal",
    mediaLabel: "Работа над проектом · вертикальный кадр 3:4",
    image: siteImages.project01,
  },
  {
    code: "ЭФ",
    title: "«Эра фантастики»",
    role: "Инициатор и организатор",
    description:
      "Культурно-образовательный проект, объединяющий науку, технологии, творчество и просвещение молодёжи.",
    points: [
      "Образовательные и просветительские программы",
      "Тематические встречи и экспертные площадки",
      "Связь науки, образования и творческих индустрий",
    ],
    tone: "orbit",
    mediaLabel: "Выставка или событие · горизонтальный кадр 4:3",
    image: siteImages.project02,
  },
  {
    code: "ЕП",
    title: "«Единство поколений»",
    role: "Инициатор и организатор",
    description:
      "Межпоколенческий проект о сохранении исторической памяти, укреплении связи поколений и гражданской ответственности молодёжи.",
    points: [
      "Молодёжные организации и кадетские корпуса",
      "Образовательные учреждения и творческие коллективы",
      "Жители Москвы и ТиНАО",
    ],
    tone: "memory",
    mediaLabel: "Форум или взаимодействие поколений · кадр 4:3",
    image: siteImages.project03,
  },
  {
    code: "ГС",
    title: "ВПК «Герои Севастополя»",
    role: "Организация и развитие военно-патриотического направления",
    description:
      "Среда для формирования гражданской ответственности, лидерских качеств и социальной активности молодёжи.",
    points: [
      "Военно- и историко-патриотическое воспитание",
      "Развитие лидерских качеств",
      "Программы с кадетскими и образовательными организациями",
    ],
    tone: "heritage",
    mediaLabel: "Участники клуба в действии · вертикальный кадр 3:4",
    image: siteImages.project04,
  },
  {
    code: "КД",
    title: "«Композиторы детям»",
    role: "Соавтор и организатор",
    description:
      "Культурно-образовательный проект по приобщению детей к классическому музыкальному наследию и формированию эстетического вкуса.",
    points: [
      "Концертные и образовательные программы",
      "Профессиональные музыканты и оперные исполнители",
      "Культурные мероприятия на площадках Москвы",
    ],
    tone: "score",
    mediaLabel: "Концертная программа · горизонтальный кадр 4:3",
    image: siteImages.project05,
  },
  {
    code: "RX",
    title: "Ramona’s Ex",
    role: "Авторский социально-экологический и профориентационный проект",
    description:
      "Инициатива в сфере осознанного потребления и креативных индустрий, объединяющая экологическую повестку и развитие профессиональных компетенций молодёжи.",
    points: [
      "Осознанное потребление и upcycling",
      "Творческие и предпринимательские навыки подростков",
      "ESG, профориентация и социальное предпринимательство",
    ],
    tone: "material",
    mediaLabel: "Предметы и участники проекта · вертикальный кадр 3:4",
    image: siteImages.project06,
  },
];

const expertise = [
  "Член экспертного совета Комитета Государственной Думы РФ по защите семьи, вопросам отцовства, материнства и детства",
  "Эксперт по вопросам обеспечения жилищных прав детей-сирот и детей, оставшихся без попечения родителей",
  "Участник экспертных рабочих групп по вопросам социальной политики и поддержки детей",
  "Эксперт комиссии по культуре Социальной платформы партии «Единая Россия» при Государственной Думе РФ · 2017–2019",
  "Член комиссии по военно-патриотическому воспитанию, работе с оборонными и поисковыми организациями ТиНАО Москвы",
];

const recognition = [
  { year: "2012", title: "Победитель конкурса «Город неравнодушных»" },
  {
    year: "2019",
    title:
      "Благодарность Департамента труда и социальной защиты населения Москвы за особый вклад в организацию работы с детьми-сиротами",
  },
  { year: "2021", title: "Победитель конкурса «Призвание»" },
  { year: "2023", title: "Победитель конкурса «Наставники»" },
];

const targetRoles = [
  "Директор по развитию",
  "Директор по ESG / устойчивому развитию",
  "Руководитель стратегических проектов",
  "Руководитель проектного офиса",
  "Директор социальных и образовательных программ",
  "Советник руководителя по развитию и партнёрским проектам",
];

function MediaPanel({
  className = "",
  code,
  label,
  image,
}: {
  className?: string;
  code: string;
  label: string;
  image?: MediaSource;
}) {
  return (
    <figure
      className={`media-panel ${image ? "has-image" : "is-placeholder"} ${className}`}
      aria-label={image?.alt ?? `Место для фотографии: ${label}`}
    >
      {image ? (
        <picture>
          {image.mobile ? <source media="(max-width: 48rem)" srcSet={image.mobile} /> : null}
          <img src={image.desktop} alt={image.alt} />
        </picture>
      ) : (
        <div className="media-ghost" aria-hidden="true">
          <span className="media-code">{code}</span>
          <span className="media-orbit" />
          <span className="media-axis" />
        </div>
      )}
      <figcaption>
        <span>{image ? "Фото" : "Фото для следующей версии"}</span>
        <p>{label}</p>
      </figcaption>
    </figure>
  );
}

export default function Home() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [projectIndex, setProjectIndex] = useState(0);
  const projectIndexRef = useRef(0);
  const projectTrack = useRef<HTMLDivElement>(null);

  const closeMenu = () => setMenuOpen(false);

  const goToProject = (nextIndex: number) => {
    const bounded = Math.max(0, Math.min(projects.length - 1, nextIndex));
    const track = projectTrack.current;
    if (!track) return;
    track.scrollTo({ left: bounded * track.clientWidth, behavior: "smooth" });
    projectIndexRef.current = bounded;
    setProjectIndex(bounded);
  };

  const updateProjectIndex = () => {
    const track = projectTrack.current;
    if (!track || track.clientWidth === 0) return;
    const next = Math.max(
      0,
      Math.min(projects.length - 1, Math.round(track.scrollLeft / track.clientWidth)),
    );
    if (next !== projectIndexRef.current) {
      projectIndexRef.current = next;
      setProjectIndex(next);
    }
  };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeMenu();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    const track = projectTrack.current;
    if (!track || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      track.scrollTo({ left: projectIndexRef.current * track.clientWidth });
    });
    observer.observe(track);
    return () => observer.disconnect();
  }, []);

  return (
    <main id="top">
      <a className="skip-link" href="#profile">
        Перейти к содержанию
      </a>

      <section className="hero" aria-labelledby="hero-title">
        <header className="site-header">
          <a className="wordmark" href="#top" aria-label="Ольга Белкова — наверх">
            ОБ
          </a>
          <nav className="desktop-nav" aria-label="Основная навигация">
            <a href="#profile">Профиль</a>
            <a href="#directions">Направления</a>
            <a href="#projects">Проекты</a>
            <a href="#experience">Опыт</a>
          </nav>
          <a className="header-contact" href="#contacts">
            Связаться <span aria-hidden="true">↗</span>
          </a>
          <button
            className="menu-button"
            type="button"
            aria-controls="mobile-menu"
            aria-expanded={menuOpen}
            aria-label={menuOpen ? "Закрыть меню" : "Открыть меню"}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <span />
            <span />
          </button>
        </header>

        <div className="hero-layout">
          <div className="hero-copy">
            <p className="eyebrow">/ executive profile · Москва /</p>
            <h1 id="hero-title">
              <span>Ольга</span>
              <span>Белкова</span>
            </h1>
            <p className="hero-lead">
              Создаёт и развивает проекты на стыке образования, технологий, культуры,
              социальной политики, ESG и развития человеческого потенциала.
            </p>
            <div className="hero-actions">
              <a className="button button-primary" href="#projects">
                Смотреть проекты <span aria-hidden="true">↓</span>
              </a>
              <a className="button button-quiet" href="/olga-belkova-cv.pdf" download>
                Скачать CV <span aria-hidden="true">↘</span>
              </a>
            </div>
          </div>

          <MediaPanel
            className="hero-media"
            code="ОБ"
            label="Главный портрет · 16:10 desktop и отдельный мобильный кроп"
            image={siteImages.hero}
          />

          <div className="hero-roles" aria-label="Профессиональные роли">
            <span>Директор по развитию</span>
            <span>Руководитель стратегических проектов</span>
            <span>ESG · развитие человеческого капитала</span>
          </div>
        </div>

        <nav
          id="mobile-menu"
          className={`mobile-menu ${menuOpen ? "is-open" : ""}`}
          aria-label="Мобильная навигация"
          aria-hidden={!menuOpen}
        >
          <a href="#profile" onClick={closeMenu} tabIndex={menuOpen ? 0 : -1}>
            <span>01</span> Профиль
          </a>
          <a href="#directions" onClick={closeMenu} tabIndex={menuOpen ? 0 : -1}>
            <span>02</span> Направления
          </a>
          <a href="#projects" onClick={closeMenu} tabIndex={menuOpen ? 0 : -1}>
            <span>03</span> Проекты
          </a>
          <a href="#experience" onClick={closeMenu} tabIndex={menuOpen ? 0 : -1}>
            <span>04</span> Опыт
          </a>
          <a href="#contacts" onClick={closeMenu} tabIndex={menuOpen ? 0 : -1}>
            <span>05</span> Контакты
          </a>
        </nav>
      </section>

      <section className="profile section" id="profile" aria-labelledby="profile-title">
        <div className="section-label">
          <span>/ профессиональный профиль /</span>
          <span>01</span>
        </div>

        <div className="profile-grid">
          <div className="profile-heading">
            <p className="eyebrow">Более 20 лет управленческого опыта</p>
            <h2 id="profile-title">
              От замысла — к команде, партнёрствам и масштабу.
            </h2>
          </div>

          <MediaPanel
            className="profile-media"
            code="20+"
            label="Поясной чёрно-белый портрет · 4:5"
            image={siteImages.profile}
          />

          <div className="profile-copy">
            <p className="profile-lead">
              Руководитель стратегических проектов с опытом управления организациями,
              международными проектами, образовательными, культурными и социально значимыми
              инициативами.
            </p>
            <p>
              Более 13 лет — Председатель Правления РОО «Центр духовного и
              патриотического воспитания молодёжи «Подросток».
            </p>
            <p>
              Опыт полного цикла: концепция, стратегия, команда, партнёрская экосистема,
              взаимодействие с органами власти и экспертным сообществом, масштабирование.
            </p>
          </div>
        </div>

        <div className="metric-row" aria-label="Масштаб деятельности">
          {metrics.map((metric) => (
            <div className="metric" key={metric.value}>
              <strong>{metric.value}</strong>
              <span>{metric.label}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="directions section" id="directions" aria-labelledby="directions-title">
        <div className="section-label">
          <span>/ направления работы /</span>
          <span>02</span>
        </div>
        <div className="directions-intro">
          <p className="eyebrow">Четыре взаимосвязанных фокуса</p>
          <h2 id="directions-title">Одна система развития.</h2>
          <p>
            Стратегия, человеческий капитал, социальное воздействие и партнёрства работают
            как единая проектная архитектура.
          </p>
        </div>
        <div className="direction-grid">
          {directions.map((direction, index) => (
            <article className={`direction-card card-${index + 1}`} key={direction.number}>
              <span>{direction.number}</span>
              <h3>{direction.title}</h3>
              <p>{direction.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="projects" id="projects" aria-labelledby="projects-title">
        <header className="projects-header">
          <div>
            <p className="eyebrow">/ авторские и стратегические проекты · 03 /</p>
            <h2 id="projects-title">Проекты</h2>
          </div>
          <p>
            Шесть инициатив на стыке образования, культуры, технологий и социальной
            ответственности. Листайте стрелками или свайпом.
          </p>
        </header>

        <div className="project-index" aria-label="Выбор проекта">
          {projects.map((project, index) => (
            <button
              type="button"
              key={project.title}
              className={projectIndex === index ? "is-active" : ""}
              aria-label={`Открыть проект ${index + 1}: ${project.title}`}
              aria-current={projectIndex === index ? "true" : undefined}
              onClick={() => goToProject(index)}
            >
              {String(index + 1).padStart(2, "0")}
            </button>
          ))}
        </div>

        <div
          className="project-carousel"
          role="region"
          aria-roledescription="карусель"
          aria-label="Авторские и стратегические проекты"
          tabIndex={0}
          onKeyDown={(event) => {
            if (event.key === "ArrowRight") goToProject(projectIndex + 1);
            if (event.key === "ArrowLeft") goToProject(projectIndex - 1);
          }}
        >
          <div className="project-track" ref={projectTrack} onScroll={updateProjectIndex}>
            {projects.map((project, index) => (
              <article
                className="project-slide"
                key={project.title}
                aria-roledescription="слайд"
                aria-label={`${index + 1} из ${projects.length}: ${project.title}`}
              >
                <MediaPanel
                  className={`project-media tone-${project.tone}`}
                  code={project.code}
                  label={project.mediaLabel}
                  image={project.image}
                />
                <div className="project-copy">
                  <div className="project-meta">
                    <span>Проект {String(index + 1).padStart(2, "0")}</span>
                    <span>{project.role}</span>
                  </div>
                  <h3>{project.title}</h3>
                  <p className="project-description">{project.description}</p>
                  <ul>
                    {project.points.map((point) => (
                      <li key={point}>{point}</li>
                    ))}
                  </ul>
                </div>
              </article>
            ))}
          </div>

          <div className="project-controls">
            <p aria-live="polite">
              <strong>{String(projectIndex + 1).padStart(2, "0")}</strong>
              <span>/ {String(projects.length).padStart(2, "0")}</span>
            </p>
            <div>
              <button
                type="button"
                onClick={() => goToProject(projectIndex - 1)}
                disabled={projectIndex === 0}
                aria-label="Предыдущий проект"
              >
                ←
              </button>
              <button
                type="button"
                onClick={() => goToProject(projectIndex + 1)}
                disabled={projectIndex === projects.length - 1}
                aria-label="Следующий проект"
              >
                →
              </button>
            </div>
          </div>
        </div>
      </section>

      <section className="experience section" id="experience" aria-labelledby="experience-title">
        <div className="section-label">
          <span>/ профессиональный опыт /</span>
          <span>04</span>
        </div>

        <div className="experience-title-row">
          <p className="eyebrow">Москва · 2013 — настоящее время</p>
          <h2 id="experience-title">13+ лет системной работы с молодёжью.</h2>
        </div>

        <article className="role-card">
          <div className="role-title">
            <span>Председатель Правления</span>
            <h3>
              Центр духовного и патриотического воспитания молодёжи «Подросток»
            </h3>
          </div>
          <div className="role-copy">
            <p>
              Стратегическое руководство организацией, реализующей проекты в сфере
              воспитания, образования, наставничества, культуры, социальной адаптации и
              развития молодёжи.
            </p>
            <details>
              <summary>Основные направления работы</summary>
              <ul>
                <li>Разработка стратегии развития организации</li>
                <li>Управление социальными, образовательными и культурными проектами</li>
                <li>Формирование команд специалистов, экспертов и волонтёров</li>
                <li>Развитие партнёрств с государством, образованием, бизнесом и НКО</li>
                <li>Организация конференций, форумов, выставок, концертов и мероприятий</li>
              </ul>
            </details>
          </div>
        </article>

        <div className="achievement-grid">
          <article>
            <span>01</span>
            <h3>Система поддержки</h3>
            <p>Создана комплексная система наставничества, воспитания и поддержки детей и молодёжи.</p>
          </article>
          <article>
            <span>02</span>
            <h3>Ранняя профилактика</h3>
            <p>
              Разработана модель поддержки через вовлечение подростков в образовательную,
              творческую и общественно значимую среду.
            </p>
          </article>
          <article>
            <span>03</span>
            <h3>Партнёрское сообщество</h3>
            <p>
              Объединены кадетские корпуса, школы, колледжи, вузы, социальные и культурные
              учреждения, педагоги, психологи и эксперты.
            </p>
          </article>
        </div>
      </section>

      <section className="expertise section" aria-labelledby="expertise-title">
        <div className="section-label">
          <span>/ экспертная и общественная деятельность /</span>
          <span>05</span>
        </div>

        <div className="expertise-grid">
          <div className="expertise-heading">
            <p className="eyebrow">Семья · детство · социальная политика</p>
            <h2 id="expertise-title">Экспертность, подкреплённая практикой.</h2>
            <p>
              Попечитель детских домов и член попечительских советов образовательных и
              социальных учреждений. Многолетняя работа с детьми-сиротами и подростками в
              трудной жизненной ситуации.
            </p>
          </div>
          <ol className="expertise-list">
            {expertise.map((item, index) => (
              <li key={item}>
                <span>{String(index + 1).padStart(2, "0")}</span>
                <p>{item}</p>
              </li>
            ))}
          </ol>
        </div>

        <div className="recognition-block" aria-labelledby="recognition-title">
          <div className="recognition-heading">
            <span>/ общественное признание /</span>
            <h3 id="recognition-title">Отмеченная работа.</h3>
          </div>
          <div className="recognition-timeline">
            {recognition.map((item) => (
              <article key={item.year}>
                <strong>{item.year}</strong>
                <p>{item.title}</p>
              </article>
            ))}
          </div>
          <p className="recognition-note">
            Также — благодарственные письма и грамоты от детских домов, школ, кадетских
            корпусов, образовательных и социальных организаций и органов социальной политики.
          </p>
        </div>
      </section>

      <section className="international section" aria-labelledby="international-title">
        <div className="section-label">
          <span>/ международный опыт и образование /</span>
          <span>06</span>
        </div>

        <div className="international-hero">
          <p className="eyebrow">Работа и управление международными проектами</p>
          <h2 id="international-title">Пять стран. Один профессиональный язык — развитие.</h2>
          <p className="countries">Япония · Кипр · Сербия · Черногория · Болгария</p>
        </div>

        <div className="international-grid">
          <article>
            <span>Международные компетенции</span>
            <ul>
              <li>Международные переговоры</li>
              <li>Развитие партнёрств</li>
              <li>Управление проектами</li>
              <li>Взаимодействие с зарубежными организациями</li>
            </ul>
          </article>
          <article>
            <span>Образование</span>
            <p>МГИИТ им. М. Ю. Сенкевича · социально-культурный сервис и туризм</p>
            <p>MBA Institute of Professional Education, University of Kragujevac · Сербия</p>
            <p>ГБОУ ДПО Центр «Профессионал» · управление закупками</p>
          </article>
          <article>
            <span>Языки</span>
            <p>Сербский — свободно</p>
            <p>Английский — рабочий уровень</p>
            <p>Японский — обучение и практика в Японии</p>
          </article>
        </div>

        <blockquote>
          От концепции и стратегии — к командам, партнёрским экосистемам и
          масштабированию инициатив.
        </blockquote>
      </section>

      <section className="contacts" id="contacts" aria-labelledby="contacts-title">
        <div className="section-label">
          <span>/ контакты /</span>
          <span>07</span>
        </div>

        <div className="contacts-grid">
          <div className="contacts-heading">
            <p className="eyebrow">Стратегические · образовательные · социальные проекты</p>
            <h2 id="contacts-title">Начнём диалог.</h2>
            <span>Москва</span>
          </div>
          <div className="contact-list">
            <a href="mailto:cgconsult@yandex.ru">
              <span>Email</span>
              <strong>cgconsult@yandex.ru</strong>
              <b aria-hidden="true">↗</b>
            </a>
            <a href="tel:+79162610658">
              <span>Телефон</span>
              <strong>+7 (916) 261-06-58</strong>
              <b aria-hidden="true">↗</b>
            </a>
            <a href="/olga-belkova-cv.pdf" download>
              <span>PDF</span>
              <strong>Скачать резюме</strong>
              <b aria-hidden="true">↓</b>
            </a>
          </div>
        </div>

        <div className="target-roles">
          <span>Целевые позиции</span>
          <div>
            {targetRoles.map((role) => (
              <p key={role}>{role}</p>
            ))}
          </div>
        </div>

        <footer>
          <p>Ольга Белкова · 2026</p>
          <a href="#top">Наверх ↑</a>
        </footer>
      </section>
    </main>
  );
}

import { DirectionsSection } from "./components/directions-section";
import { HeroExperience, type HeroMediaSource } from "./components/hero-experience";
import { ProfileStory } from "./components/profile-story";
import {
  ProjectsShowcase,
  type ProjectMediaMap,
} from "./components/projects-showcase";

type MediaSource = HeroMediaSource;

// All photography is connected here. The first version intentionally uses
// editorial placeholders until approved photographs are supplied.
const siteImages: {
  hero?: MediaSource;
  profile?: MediaSource;
  projects?: ProjectMediaMap;
} = {};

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

export default function Home() {
  return (
    <main id="top">
      <a className="skip-link" href="#profile">
        Перейти к содержанию
      </a>

      <HeroExperience image={siteImages.hero} menuImage={siteImages.profile ?? siteImages.hero} />

      <ProfileStory />

      <DirectionsSection />

      <ProjectsShowcase images={siteImages.projects} />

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

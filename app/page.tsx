import { DirectionsSection } from "./components/directions-section";
import { ExperienceSection } from "./components/experience-section";
import { HeroExperience, type HeroMediaSource } from "./components/hero-experience";
import { HorizontalJourney } from "./components/horizontal-journey";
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

      <HeroExperience image={siteImages.hero} />

      <HorizontalJourney>
        <ProfileStory />
        <DirectionsSection />
        <ExperienceSection />
      </HorizontalJourney>

      <ProjectsShowcase images={siteImages.projects} />

      <section className="expertise section" aria-labelledby="expertise-title">
        <div className="section-label">
          <span>экспертная и общественная деятельность</span>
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
            <span>общественное признание</span>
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
          <span>международный опыт и образование</span>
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
          <span>контакты</span>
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

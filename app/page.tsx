import { DirectionsSection } from "./components/directions-section";
import { ExpertiseSection } from "./components/expertise-section";
import { ExperienceSection } from "./components/experience-section";
import { HeroExperience, type HeroMediaSource } from "./components/hero-experience";
import { HorizontalJourney } from "./components/horizontal-journey";
import { InternationalSection } from "./components/international-section";
import { ProfileStory } from "./components/profile-story";
import { RecognitionSection } from "./components/recognition-section";
import {
  ProjectsShowcase,
  type ProjectMediaMap,
} from "./components/projects-showcase";

type MediaSource = HeroMediaSource;

// All photography is connected here. WebP renditions are generated from
// assets/originals/ by scripts/optimize-images.mjs; originals stay out of
// the public bundle.
const siteImages: {
  hero?: MediaSource;
  profile?: MediaSource;
  projects?: ProjectMediaMap;
} = {
  hero: {
    desktop: "/images/Profile.webp",
    mobile: "/images/Profile-mobile.webp",
    alt: "Ольга Белкова",
  },
  projects: {
    ai: {
      desktop: "/images/ai-simulator.webp",
      mobile: "/images/ai-simulator-mobile.webp",
      alt: "Команда проекта AI-симулятора в Государственной Думе",
    },
    fantasy: {
      desktop: "/images/era-of-science-fiction.webp",
      mobile: "/images/era-of-science-fiction-mobile.webp",
      alt: "Участники культурно-образовательного проекта «Эра Фантастики»",
    },
    generations: {
      desktop: "/images/unity-of-generations.webp",
      mobile: "/images/unity-of-generations-mobile.webp",
      alt: "Участники проекта «Единство поколений» на открытом мероприятии",
    },
    composers: {
      desktop: "/images/composers-for-children.webp",
      mobile: "/images/composers-for-children-mobile.webp",
      alt: "Участники концертной программы «Композиторы детям»",
    },
    ramonas: {
      desktop: "/images/ramonas-ex.webp",
      mobile: "/images/ramonas-ex-mobile.webp",
      alt: "Показ социально-экологического проекта Ramona’s Ex",
    },
  },
};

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

      <ExpertiseSection />
      <RecognitionSection />
      <InternationalSection />

      <section className="contacts" id="contacts" aria-labelledby="contacts-title">
        <div className="section-label">
          <span>контакты</span>
          <span>08</span>
        </div>

        <div className="contacts-grid">
          <div className="contacts-heading">
            <p className="eyebrow">Стратегические · образовательные · социальные проекты</p>
            <h2 id="contacts-title">Начнём диалог</h2>
            <span>Москва</span>
          </div>
          <div className="contact-list">
            <a href="mailto:belkova0a@yandex.ru">
              <span>Email</span>
              <strong>belkova0a@yandex.ru</strong>
              <i
                className="contact-action-icon contact-action-icon-external"
                aria-hidden="true"
              />
            </a>
            <a href="tel:+79162610658">
              <span>Телефон</span>
              <strong>+7 916 261-06-58</strong>
              <i
                className="contact-action-icon contact-action-icon-external"
                aria-hidden="true"
              />
            </a>
            <a href="https://t.me/OAbelkova">
              <span>TELEGRAM</span>
              <strong>@OAbelkova</strong>
              <i
                className="contact-action-icon contact-action-icon-external"
                aria-hidden="true"
              />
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
          <a href="#top">
            Наверх
            <i className="footer-up-icon" aria-hidden="true" />
          </a>
        </footer>
      </section>
    </main>
  );
}

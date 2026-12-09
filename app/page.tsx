import { DirectionsSection } from "./components/directions-section";
import { ExpertiseSection } from "./components/expertise-section";
import { ExperienceSection } from "./components/experience-section";
import { HeroExperience } from "./components/hero-experience";
import { HorizontalJourney } from "./components/horizontal-journey";
import { InternationalSection } from "./components/international-section";
import { ProfileStory } from "./components/profile-story";
import { RecognitionSection } from "./components/recognition-section";
import { ProjectsShowcase } from "./components/projects-showcase";
import { contactLinks, siteImages, targetRoles } from "@/content/site";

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
            <a href={contactLinks.email.href}>
              <span>Email</span>
              <strong>{contactLinks.email.text}</strong>
              <i
                className="contact-action-icon contact-action-icon-external"
                aria-hidden="true"
              />
            </a>
            <a href={contactLinks.phone.href}>
              <span>Телефон</span>
              <strong>{contactLinks.phone.text}</strong>
              <i
                className="contact-action-icon contact-action-icon-external"
                aria-hidden="true"
              />
            </a>
            <a href={contactLinks.telegram.href}>
              <span>TELEGRAM</span>
              <strong>{contactLinks.telegram.text}</strong>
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

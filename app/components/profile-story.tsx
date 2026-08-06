import {
  KineticTextCylinder,
  type KineticMetric,
} from "./kinetic-text-cylinder";

const profileMetrics: KineticMetric[] = [
  { value: "20+", label: "лет управленческого опыта" },
  { value: "13+", label: "лет во главе Центра «Подросток»" },
  { value: "10000+", label: "участников проектов и мероприятий" },
  { value: "1000+", label: "детей получили поддержку" },
  { value: "250+", label: "человек в волонтёрском активе" },
];

export function ProfileStory() {
  return (
    <section className="profile-story" id="profile" aria-labelledby="profile-title">
      <div className="profile-story-frame">
        <div className="section-label profile-story-label">
          <span>/ профессиональный профиль /</span>
          <span>01</span>
        </div>

        <h2 className="profile-story-title" id="profile-title">
          От замысла — к команде,
          <br />
          партнёрствам и масштабу.
        </h2>

        <div className="profile-story-grid">
          <div className="profile-story-metrics-block">
            <KineticTextCylinder metrics={profileMetrics} />
          </div>

          <div className="profile-story-copy">
            <p className="profile-story-statement">
              Руководитель стратегических проектов с опытом управления организациями,
              международными проектами, образовательными, культурными и социально
              значимыми инициативами.
            </p>

            <p className="profile-story-summary">
              <strong>Опыт полного цикла.</strong>
              Концепция, стратегия, команда, партнёрская экосистема, взаимодействие с
              органами власти и экспертным сообществом, масштабирование.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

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
    <section
      className="grand-scale horizontal-panel"
      id="profile"
      aria-labelledby="profile-title"
    >
      <div className="grand-scale-frame">
        <div className="section-label grand-scale-label">
          <span>грандиозные охваты</span>
          <span>01</span>
        </div>

        <h2
          className="grand-scale-title"
          id="profile-title"
          aria-label="От замысла — к команде, партнёрствам и масштабу"
        >
          <span className="grand-scale-title-wide" aria-hidden="true">
            От замысла — к команде,
          </span>
          <span className="grand-scale-title-wide" aria-hidden="true">
            партнёрствам и масштабу
          </span>
          <span className="grand-scale-title-compact" aria-hidden="true">
            Грандиозный
          </span>
          <span className="grand-scale-title-compact" aria-hidden="true">
            масштаб
          </span>
        </h2>

        <div className="grand-scale-visual">
          <KineticTextCylinder metrics={profileMetrics} />
          <p className="grand-scale-hint">Вращайте, чтобы увидеть все показатели</p>
        </div>
      </div>
    </section>
  );
}

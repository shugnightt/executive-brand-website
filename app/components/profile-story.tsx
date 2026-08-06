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
          <span>грандиозный масштаб</span>
          <span>01</span>
        </div>

        <h2 className="grand-scale-title" id="profile-title">
          <span>От замысла — к команде,</span>
          <span>партнёрствам и масштабу.</span>
        </h2>

        <div className="grand-scale-visual">
          <KineticTextCylinder metrics={profileMetrics} />
        </div>
      </div>
    </section>
  );
}

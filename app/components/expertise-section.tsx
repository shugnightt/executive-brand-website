"use client";

import { useRef, useState, useSyncExternalStore } from "react";

const mobileExpertiseQuery = "(max-width: 48rem)";

function subscribeToMobileExpertise(callback: () => void) {
  const mediaQuery = window.matchMedia(mobileExpertiseQuery);
  mediaQuery.addEventListener("change", callback);

  return () => mediaQuery.removeEventListener("change", callback);
}

function getMobileExpertiseSnapshot() {
  return window.matchMedia(mobileExpertiseQuery).matches;
}

function getMobileExpertiseServerSnapshot() {
  return false;
}

const expertiseItems = [
  {
    title: "Экспертный совет Государственной Думы",
    text: "Член экспертного совета Комитета Государственной Думы РФ по защите семьи, вопросам отцовства, материнства и детства.",
  },
  {
    title: "Жилищные права детей-сирот",
    text: "Эксперт Комиссии по регулированию жилищных вопросов детей-сирот и лиц из их числа Общественного совета при Министерстве строительства и жилищно-коммунального хозяйства Российской Федерации.",
  },
  {
    title: "Социальная политика и поддержка детей",
    text: "Участник экспертных рабочих групп по вопросам социальной политики и поддержки детей.",
  },
  {
    title: "Культура и социальная платформа",
    text: "Эксперт Комиссии по культуре Социальной платформы при Государственной Думе РФ в 2017–2019 годах. Участник стратегических сессий.",
  },
  {
    title: "Военно-патриотическое воспитание",
    text: "Член Комиссии по военно-патриотическому воспитанию, работе с оборонными и поисковыми организациями ТиНАО Москвы.",
  },
] as const;

export function ExpertiseSection() {
  const [activeIndex, setActiveIndex] = useState<number | null>(0);
  const listRef = useRef<HTMLOListElement>(null);
  const isMobile = useSyncExternalStore(
    subscribeToMobileExpertise,
    getMobileExpertiseSnapshot,
    getMobileExpertiseServerSnapshot,
  );

  const handleMobileScroll = () => {
    const list = listRef.current;
    if (!list || list.clientHeight === 0) return;

    const nextIndex = Math.round(list.scrollTop / list.clientHeight);
    setActiveIndex(Math.min(expertiseItems.length - 1, Math.max(0, nextIndex)));
  };

  return (
    <section
      className="expertise-story"
      id="expertise"
      aria-labelledby="expertise-title"
    >
      <div className="section-label expertise-story-label">
        <span>экспертная и общественная деятельность</span>
        <span>05</span>
      </div>

      <div className="expertise-story-layout">
        <header className="expertise-story-heading">
          <p className="eyebrow">Семья · детство · социальная политика</p>
          <h2 id="expertise-title">Экспертность, подкреплённая практикой</h2>
          <p className="expertise-story-intro">
            Попечитель детских домов и член попечительских советов образовательных и
            социальных учреждений. Многолетняя работа с детьми-сиротами и подростками
            в трудной жизненной ситуации.
          </p>
          <p className="expertise-story-swipe" aria-hidden="true">
            Проведите вверх, чтобы перейти к следующему направлению
          </p>
        </header>

        <div className="expertise-story-services">
          <ol
            className="expertise-story-list"
            ref={listRef}
            onScroll={handleMobileScroll}
            aria-label="Направления экспертной деятельности"
          >
            {expertiseItems.map((item, index) => {
              const isActive = activeIndex === index;
              const number = String(index + 1).padStart(2, "0");
              const content = (
                <>
                  <span className="expertise-story-index">{number}</span>
                  <span className="expertise-story-copy">
                    <strong>{item.title}</strong>
                    <span id={`expertise-detail-${number}`}>{item.text}</span>
                  </span>
                  {!isMobile ? (
                    <span className="expertise-story-action" aria-hidden="true">
                      {isActive ? "−" : "+"}
                    </span>
                  ) : null}
                </>
              );

              return (
                <li
                  className={isActive ? "is-active" : undefined}
                  key={item.title}
                >
                  {isMobile ? (
                    <article className="expertise-story-card">{content}</article>
                  ) : (
                    <button
                      type="button"
                      className="expertise-story-card"
                      aria-expanded={isActive}
                      aria-controls={`expertise-detail-${number}`}
                      onClick={() => setActiveIndex(isActive ? null : index)}
                      onMouseEnter={() => setActiveIndex(index)}
                      onFocus={() => setActiveIndex(index)}
                    >
                      {content}
                    </button>
                  )}
                </li>
              );
            })}
          </ol>

          <p className="expertise-story-progress" aria-live="polite">
            <span>{String((activeIndex ?? 0) + 1).padStart(2, "0")}</span>
            <span aria-hidden="true">/</span>
            <span>{String(expertiseItems.length).padStart(2, "0")}</span>
          </p>
        </div>
      </div>
    </section>
  );
}

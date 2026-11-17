"use client";

import {
  type KeyboardEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

export type HeroMediaSource = {
  desktop: string;
  mobile?: string;
  alt: string;
};

type HeroExperienceProps = {
  image?: HeroMediaSource;
};

const menuItems = [
  { label: "Главная", href: "#top" },
  { label: "Проекты", href: "#projects" },
  { label: "Обо мне", href: "#profile" },
  { label: "Контакты", href: "#contacts" },
];

const clamp = (value: number) => Math.min(1, Math.max(0, value));
const easeOut = (value: number) => 1 - Math.pow(1 - clamp(value), 3);

function Portrait({ image, className = "" }: { image?: HeroMediaSource; className?: string }) {
  return (
    <div className={`hero-picture ${image ? "has-image" : "is-placeholder"} ${className}`}>
      {image ? (
        <picture>
          {image.mobile ? <source media="(max-width: 48rem)" srcSet={image.mobile} /> : null}
          <img
            src={image.desktop}
            alt={image.alt}
            width={3000}
            height={4000}
            fetchPriority="high"
            decoding="async"
          />
        </picture>
      ) : (
        <div className="hero-image-placeholder" aria-hidden="true">
          <span>ОБ</span>
          <i />
          <i />
        </div>
      )}
    </div>
  );
}

export function HeroExperience({ image }: HeroExperienceProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const heroRef = useRef<HTMLElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  const closeMenu = useCallback(() => setMenuOpen(false), []);

  useEffect(() => {
    const hero = heroRef.current;
    if (!hero) return;
    const stage = hero.querySelector<HTMLElement>(".hero-stage");

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0;

    const renderProgress = () => {
      frame = 0;

      if (reducedMotion.matches) {
        hero.style.setProperty("--hero-title-x", "0vw");
        hero.style.setProperty("--hero-title-opacity", "1");
        hero.style.setProperty("--hero-lead-y", "0vh");
        hero.style.setProperty("--hero-lead-opacity", "1");
        hero.style.setProperty("--hero-actions-opacity", "1");
        hero.style.setProperty("--hero-actions-y", "0rem");
        hero.style.setProperty("--hero-roles-opacity", "1");
        hero.style.setProperty("--hero-image-scale", "1");
        hero.style.setProperty("--hero-shade", "0.72");
        hero.style.setProperty("--hero-scroll-opacity", "0");
        return;
      }

      const bounds = hero.getBoundingClientRect();
      const viewportHeight = stage?.clientHeight ?? window.innerHeight;
      const distance = Math.max(1, hero.offsetHeight - viewportHeight);
      const progress = clamp(-bounds.top / distance);
      const titleProgress = easeOut(progress / 0.42);
      const leadProgress = easeOut((progress - 0.18) / 0.55);
      const actionsProgress = easeOut((progress - 0.5) / 0.38);
      const rolesProgress = easeOut((progress - 0.68) / 0.24);

      hero.style.setProperty("--hero-title-x", `${-44 * (1 - titleProgress)}vw`);
      hero.style.setProperty("--hero-title-opacity", `${titleProgress}`);
      hero.style.setProperty("--hero-lead-y", `${22 * (1 - leadProgress)}vh`);
      hero.style.setProperty("--hero-lead-opacity", `${leadProgress}`);
      hero.style.setProperty("--hero-actions-opacity", `${actionsProgress}`);
      hero.style.setProperty("--hero-actions-y", `${1.2 * (1 - actionsProgress)}rem`);
      hero.style.setProperty("--hero-roles-opacity", `${rolesProgress}`);
      hero.style.setProperty("--hero-image-scale", `${1.08 - progress * 0.08}`);
      hero.style.setProperty("--hero-shade", `${0.14 + progress * 0.78}`);
      hero.style.setProperty("--hero-scroll-opacity", `${1 - easeOut(progress / 0.3)}`);
    };

    const requestRender = () => {
      if (frame) return;
      frame = window.requestAnimationFrame(renderProgress);
    };

    renderProgress();
    window.addEventListener("scroll", requestRender, { passive: true });
    window.addEventListener("resize", requestRender);
    reducedMotion.addEventListener("change", requestRender);

    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      window.removeEventListener("scroll", requestRender);
      window.removeEventListener("resize", requestRender);
      reducedMotion.removeEventListener("change", requestRender);
    };
  }, []);

  useEffect(() => {
    if (!menuOpen) return;

    previousFocusRef.current = document.activeElement as HTMLElement | null;
    document.body.classList.add("menu-is-open");
    const focusTimer = window.setTimeout(() => closeButtonRef.current?.focus(), 80);

    // aria-modal tells assistive tech to ignore the page behind the dialog,
    // but keyboard/pointer users can still reach it. Make every sibling of
    // the menu inert for the duration, so the modal really is the only
    // interactive island (the menu element is a sibling, so it stays live).
    const menu = menuRef.current;
    const siblings = menu
      ? Array.from(menu.parentElement?.children ?? []).filter(
          (element) => element !== menu,
        )
      : [];
    const inertBefore = new Map<HTMLElement, boolean>();
    siblings.forEach((element) => {
      if (element instanceof HTMLElement) {
        inertBefore.set(element, element.inert);
        element.inert = true;
      }
    });

    return () => {
      window.clearTimeout(focusTimer);
      document.body.classList.remove("menu-is-open");
      inertBefore.forEach((wasInert, element) => {
        element.inert = wasInert;
      });
      previousFocusRef.current?.focus();
    };
  }, [menuOpen]);

  const handleMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeMenu();
      return;
    }

    if (event.key !== "Tab" || !menuRef.current) return;

    const focusable = Array.from(
      menuRef.current.querySelectorAll<HTMLElement>('a[href], button:not([disabled])'),
    ).filter((element) => element.tabIndex !== -1);

    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];

    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  return (
    <>
      <header className="site-header">
        <a className="header-expertise" href="#profile">
          Chief Strategy & Human Capital Officer
        </a>

        <a className="header-name" href="#top" aria-label="Ольга Белкова — наверх">
          Ольга Белкова
        </a>

        <div className="header-links">
          <a href="#contacts">Сотрудничество</a>
          <a href="#profile">Обо мне</a>
          <button
            ref={menuButtonRef}
            className="menu-button"
            type="button"
            aria-controls="site-menu"
            aria-expanded={menuOpen}
            aria-label="Открыть меню"
            onClick={() => setMenuOpen(true)}
          >
            <span />
            <span />
          </button>
        </div>
      </header>

      <div
        ref={menuRef}
        id="site-menu"
        className={`fullscreen-menu ${menuOpen ? "is-open" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label="Основное меню"
        aria-hidden={!menuOpen}
        onKeyDown={handleMenuKeyDown}
      >
        <div className="menu-topline">
          <a href="#top" onClick={closeMenu} tabIndex={menuOpen ? 0 : -1}>
            Ольга Белкова
          </a>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={closeMenu}
            tabIndex={menuOpen ? 0 : -1}
          >
            Закрыть
          </button>
        </div>

        <nav className="menu-primary" aria-label="Разделы сайта">
          {menuItems.map((item, index) => (
            <a
              key={item.href}
              className={`menu-link menu-link-${index + 1}`}
              href={item.href}
              onClick={closeMenu}
              tabIndex={menuOpen ? 0 : -1}
              style={{ transitionDelay: menuOpen ? `${180 + index * 65}ms` : "0ms" }}
            >
              <span>{item.label}</span>
            </a>
          ))}
        </nav>

        <div className="menu-contacts">
          <a href="mailto:belkova0a@yandex.ru" tabIndex={menuOpen ? 0 : -1}>
            belkova0a@yandex.ru
          </a>
          <a href="tel:+79162610658" tabIndex={menuOpen ? 0 : -1}>
            +7 916 261-06-58
          </a>
        </div>

        <div className="menu-socials">
          <a href="https://vk.ru/id597916556" tabIndex={menuOpen ? 0 : -1}>
            VK · Личная страница
          </a>
          <a href="https://vk.ru/podrostokcenter" tabIndex={menuOpen ? 0 : -1}>
            VK · Центр «Подросток»
          </a>
          <a href="https://t.me/OAbelkova" tabIndex={menuOpen ? 0 : -1}>
            TELEGRAM
          </a>
        </div>
      </div>

      <section ref={heroRef} className="hero" aria-labelledby="hero-title">
        <div className="hero-stage">
          <div className="hero-layout">
            <div className="hero-copy">
              <p className="eyebrow hero-eyebrow">стратегическое развитие · Москва</p>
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
                  Смотреть проекты
                  <span
                    className="hero-action-icon hero-action-icon-down"
                    aria-hidden="true"
                  />
                </a>
                <a className="button button-quiet" href="#contacts">
                  Связаться
                  <span
                    className="hero-action-icon hero-action-icon-contact"
                    aria-hidden="true"
                  />
                </a>
              </div>
            </div>

            <div className="hero-media">
              <Portrait image={image} />
              <div className="hero-image-shade" aria-hidden="true" />
            </div>

            <div className="hero-roles" aria-label="Профессиональные роли">
              <span>Стратегическое развитие</span>
              <span>Человеческий капитал</span>
              <span>Социальные инвестиции · ESG</span>
            </div>

            <p className="hero-scroll-note" aria-hidden="true">
              Прокрутите <span className="hero-action-icon hero-action-icon-down" />
            </p>
          </div>
        </div>
      </section>
    </>
  );
}

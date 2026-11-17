export type MediaSource = {
  desktop: string;
  mobile?: string;
  alt: string;
};

export type ProjectMediaMap = Partial<
  Record<
    "ai" | "fantasy" | "generations" | "composers" | "ramonas",
    MediaSource
  >
>;

// All photography is connected here. WebP renditions are generated from
// assets/originals/ by scripts/optimize-images.mjs; originals stay out of
// the public bundle.
export const siteImages: {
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

export const targetRoles: readonly string[] = [
  "Директор по развитию",
  "Директор по ESG / устойчивому развитию",
  "Руководитель стратегических проектов",
  "Руководитель проектного офиса",
  "Директор социальных и образовательных программ",
  "Советник руководителя по развитию и партнёрским проектам",
];
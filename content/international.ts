type CityDetail = {
  meta: string;
  title: string;
  text?: string;
};

export type City = {
  id: string;
  country: string;
  city: string;
  latin: string;
  code: string;
  latitude: number;
  longitude: number;
  details: readonly CityDetail[];
  image: {
    src: string;
    alt: string;
    position: string;
  };
};

export const cities: readonly City[] = [
  {
    id: "moscow",
    country: "Россия",
    city: "Москва",
    latin: "Moscow",
    code: "RU",
    latitude: 55.7558,
    longitude: 37.6173,
    image: {
      src: "/images/Moscow.webp",
      alt: "Панорама Московского Кремля и Москвы-реки",
      position: "center 56%",
    },
    details: [
      {
        meta: "1992–1994 · Образование",
        title: "Высшая школа по туризму и гостиничному хозяйству при Правительстве Москвы",
      },
      {
        meta: "2006–2009 · Образование",
        title: "МГИИТ им. М. Ю. Сенкевича",
        text: "Специальность — социально-культурный сервис и туризм.",
      },
      {
        meta: "1999–2005",
        title: "«Тур XXI века» · генеральный директор",
        text: "Управление бизнесом, развитие международных связей, партнёрских проектов и деловых коммуникаций.",
      },
      {
        meta: "2017",
        title: "Государственная Дума РФ",
        text: "Экспертная деятельность.",
      },
    ],
  },
  {
    id: "tokyo",
    country: "Япония",
    city: "Токио",
    latin: "Tokyo",
    code: "JP",
    latitude: 35.6762,
    longitude: 139.6503,
    image: {
      src: "/images/tokyo.webp",
      alt: "Панорама Токио с Токийской телебашней",
      position: "center 50%",
    },
    details: [
      {
        meta: "1994–1995 · 1998–1999",
        title: "Международная профессиональная практика",
        text: "Обучение японскому языку и работа в японской культурной и профессиональной среде.",
      },
      {
        meta: "Ключевой результат",
        title: "Межкультурная коммуникация",
        text: "Международный профессиональный опыт и компетенции взаимодействия с зарубежными партнёрами.",
      },
    ],
  },
  {
    id: "belgrade",
    country: "Сербия",
    city: "Белград",
    latin: "Belgrade",
    code: "RS",
    latitude: 44.7866,
    longitude: 20.4489,
    image: {
      src: "/images/belgrade.webp",
      alt: "Панорама Белграда",
      position: "center 52%",
    },
    details: [
      {
        meta: "2009–2012",
        title: "Инвестиционный и управленческий консалтинг",
        text: "Разработка и сопровождение инвестиционных проектов, подготовка проектной документации и развитие международного консалтингового направления.",
      },
      {
        meta: "2012–2014 · Болгария / Сербия",
        title: "Green Houses · трансфер инновационных технологий",
        text: "Подготовка международного проекта в сфере инновационных агротехнологий.",
      },
      {
        meta: "2014–2016 · Россия / Сербия",
        title: "Международное корпоративное сотрудничество",
        text: "Представление интересов зарубежной компании в России и развитие деловых связей с российскими нефтегазовыми компаниями.",
      },
    ],
  },
  {
    id: "podgorica",
    country: "Черногория",
    city: "Подгорица",
    latin: "Podgorica",
    code: "ME",
    latitude: 42.4304,
    longitude: 19.2594,
    image: {
      src: "/images/podgorica.webp",
      alt: "Панорама Подгорицы и мост Миллениум",
      position: "center 50%",
    },
    details: [
      {
        meta: "2005–2012",
        title: "Международные инвестиционные проекты",
        text: "Инвестиционные сделки и управление недвижимостью",
      },
    ],
  },
  {
    id: "sofia",
    country: "Болгария",
    city: "София",
    latin: "Sofia",
    code: "BG",
    latitude: 42.6977,
    longitude: 23.3219,
    image: {
      src: "/images/sofia.webp",
      alt: "Собор Александра Невского в Софии",
      position: "center 52%",
    },
    details: [
      {
        meta: "2012–2014 · Болгария / Сербия",
        title: "Green Houses · трансфер инновационных технологий",
        text: "Подготовка к реализации международного проекта в сфере инновационных агротехнологий.",
      },
    ],
  },
  {
    id: "paphos",
    country: "Кипр",
    city: "Пафос",
    latin: "Cyprus",
    code: "CY",
    latitude: 34.7754,
    longitude: 32.4245,
    image: {
      src: "/images/nicosia.webp",
      alt: "Городская улица на Кипре",
      position: "center 50%",
    },
    details: [
      {
        meta: "2001–2003",
        title: "Международный инвестиционный проект",
        text: "Управление российско-кипрским инвестиционным проектом, проектной командой и реализацией строительных работ.",
      },
    ],
  },
] as const;

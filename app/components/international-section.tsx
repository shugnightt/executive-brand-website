"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

type CityDetail = {
  meta: string;
  title: string;
  text?: string;
};

type City = {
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

const cities: readonly City[] = [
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

const GLOBE_RADIUS = 1.72;
const DEG_TO_RAD = Math.PI / 180;

function cityVector(city: Pick<City, "latitude" | "longitude">, radius = GLOBE_RADIUS) {
  const latitude = city.latitude * DEG_TO_RAD;
  const longitude = city.longitude * DEG_TO_RAD;
  const latitudeRadius = Math.cos(latitude) * radius;

  return new THREE.Vector3(
    latitudeRadius * Math.sin(longitude),
    Math.sin(latitude) * radius,
    latitudeRadius * Math.cos(longitude),
  );
}

function easeInOutCubic(value: number) {
  return value < 0.5
    ? 4 * value * value * value
    : 1 - Math.pow(-2 * value + 2, 3) / 2;
}

function scrollToMobilePanel(element: HTMLElement | null) {
  if (!element) return;

  const headerHeight =
    document.querySelector<HTMLElement>(".site-header")?.getBoundingClientRect().height ?? 0;
  // The mobile card reveal adds/removes a 1rem flex gap; include it so scroll
  // anchoring still leaves the panel fully below the fixed header.
  const breathingRoom = 16 + Math.min(13, Math.max(8, window.innerHeight * 0.015));
  let layoutTop = 0;
  let current: HTMLElement | null = element;

  while (current) {
    layoutTop += current.offsetTop;
    current = current.offsetParent as HTMLElement | null;
  }

  const top = layoutTop - headerHeight - breathingRoom;
  const root = document.documentElement;
  const previousScrollBehavior = root.style.scrollBehavior;

  root.style.scrollBehavior = "auto";
  window.scrollTo({ left: 0, top: Math.max(0, top), behavior: "auto" });
  root.style.scrollBehavior = previousScrollBehavior;
}

function greatCirclePoints(start: THREE.Vector3, end: THREE.Vector3, segments = 72) {
  const startDirection = start.clone().normalize();
  const endDirection = end.clone().normalize();
  const angle = Math.acos(THREE.MathUtils.clamp(startDirection.dot(endDirection), -1, 1));
  const sinAngle = Math.sin(angle);
  const points: THREE.Vector3[] = [];

  for (let index = 0; index <= segments; index += 1) {
    const progress = index / segments;
    const firstWeight = Math.sin((1 - progress) * angle) / sinAngle;
    const secondWeight = Math.sin(progress * angle) / sinAngle;
    const lift = Math.sin(Math.PI * progress) * 0.32;
    const point = startDirection
      .clone()
      .multiplyScalar(firstWeight)
      .add(endDirection.clone().multiplyScalar(secondWeight))
      .normalize()
      .multiplyScalar(GLOBE_RADIUS + 0.065 + lift);
    points.push(point);
  }

  return points;
}

type GlobeProps = {
  activeId: string | null;
  onSelect: (cityId: string) => void;
};

function InternationalGlobe({ activeId, onSelect }: GlobeProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const markerRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const leaderLineRefs = useRef<Array<SVGLineElement | null>>([]);
  const worldRef = useRef<THREE.Group | null>(null);
  const activeIdRef = useRef<string | null>(activeId);
  const startQuaternionRef = useRef(new THREE.Quaternion());
  const targetQuaternionRef = useRef(new THREE.Quaternion());
  const transitionStartedAtRef = useRef(0);
  const idleResumeAtRef = useRef(0);
  const [renderState, setRenderState] = useState<"loading" | "ready" | "fallback">(
    "loading",
  );

  useEffect(() => {
    activeIdRef.current = activeId;
    const world = worldRef.current;
    if (!world) return;

    const selected =
      cities.find((city) => city.id === activeId) ??
      cities.find((city) => city.id === "moscow");
    if (!selected) return;

    startQuaternionRef.current.copy(world.quaternion);
    targetQuaternionRef.current.setFromUnitVectors(
      cityVector(selected).normalize(),
      new THREE.Vector3(0, 0, 1),
    );
    transitionStartedAtRef.current = performance.now();
    idleResumeAtRef.current = performance.now() + 1650;
  }, [activeId]);

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    let renderer: THREE.WebGLRenderer | null = null;
    let resizeObserver: ResizeObserver | null = null;
    let intersectionObserver: IntersectionObserver | null = null;
    let disposed = false;
    let inViewport = true;
    let pageVisible = !document.hidden;
    let lastFrame = performance.now();
    let removeVisibilityListener = () => {};
    let removeInteractionListeners = () => {};
    let removeContextListeners = () => {};
    let removeMotionListener = () => {};

    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();
    const textures = new Set<THREE.Texture>();
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const vectors = cities.map((city) => cityVector(city, GLOBE_RADIUS + 0.035));

    const registerGeometry = <T extends THREE.BufferGeometry>(geometry: T) => {
      geometries.add(geometry);
      return geometry;
    };

    const registerMaterial = <T extends THREE.Material>(material: T) => {
      materials.add(material);
      return material;
    };

    const dispose = () => {
      renderer?.setAnimationLoop(null);
      resizeObserver?.disconnect();
      intersectionObserver?.disconnect();
      geometries.forEach((geometry) => geometry.dispose());
      materials.forEach((material) => material.dispose());
      textures.forEach((texture) => texture.dispose());
      renderer?.dispose();
      worldRef.current = null;
      renderer = null;
    };

    try {
      renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
      });
      renderer.setClearColor(0x000000, 0);
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.18;

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(33, 1, 0.1, 30);
      camera.position.set(0, 0, 6.2);

      const world = new THREE.Group();
      const initialHub = cities.find((city) => city.id === "moscow")!;
      world.quaternion.setFromUnitVectors(
        cityVector(initialHub).normalize(),
        new THREE.Vector3(0, 0, 1),
      );
      worldRef.current = world;
      idleResumeAtRef.current = performance.now() + 1200;
      scene.add(world);

      const initiallySelected = cities.find((city) => city.id === activeIdRef.current);
      if (initiallySelected) {
        startQuaternionRef.current.copy(world.quaternion);
        targetQuaternionRef.current.setFromUnitVectors(
          cityVector(initiallySelected).normalize(),
          new THREE.Vector3(0, 0, 1),
        );
        transitionStartedAtRef.current = performance.now();
      }

      const globeTexture = new THREE.TextureLoader().load(
        "/globe/world-light.svg",
        () => {
          if (!disposed) setRenderState("ready");
        },
        undefined,
        (error) => {
          console.warn("Globe texture could not be loaded", error);
          if (!disposed) setRenderState("fallback");
        },
      );
      globeTexture.colorSpace = THREE.SRGBColorSpace;
      globeTexture.wrapS = THREE.RepeatWrapping;
      globeTexture.anisotropy = Math.min(renderer.capabilities.getMaxAnisotropy(), 12);
      textures.add(globeTexture);

      const globeMaterial = registerMaterial(
        new THREE.MeshPhysicalMaterial({
          color: 0xffffff,
          map: globeTexture,
          metalness: 0.03,
          roughness: 0.7,
          clearcoat: 0.18,
          clearcoatRoughness: 0.72,
        }),
      );
      const globeGeometry = registerGeometry(new THREE.SphereGeometry(GLOBE_RADIUS, 96, 64));
      const globeMesh = new THREE.Mesh(globeGeometry, globeMaterial);
      globeMesh.rotation.y = -Math.PI / 2;
      world.add(globeMesh);

      const atmosphereMaterial = registerMaterial(
        new THREE.MeshBasicMaterial({
          color: 0xe5e4df,
          transparent: true,
          opacity: 0.14,
          side: THREE.BackSide,
          depthWrite: false,
        }),
      );
      const atmosphereGeometry = registerGeometry(
        new THREE.SphereGeometry(GLOBE_RADIUS * 1.035, 64, 48),
      );
      world.add(new THREE.Mesh(atmosphereGeometry, atmosphereMaterial));

      const gridMaterial = registerMaterial(
        new THREE.LineBasicMaterial({
          color: 0x4c504b,
          transparent: true,
          opacity: 0.27,
          depthWrite: false,
        }),
      );

      for (let latitude = -60; latitude <= 60; latitude += 30) {
        const points: THREE.Vector3[] = [];
        for (let longitude = -180; longitude <= 180; longitude += 3) {
          points.push(cityVector({ latitude, longitude }, GLOBE_RADIUS * 1.004));
        }
        const geometry = registerGeometry(new THREE.BufferGeometry().setFromPoints(points));
        world.add(new THREE.Line(geometry, gridMaterial));
      }

      for (let longitude = -150; longitude <= 180; longitude += 30) {
        const points: THREE.Vector3[] = [];
        for (let latitude = -90; latitude <= 90; latitude += 3) {
          points.push(cityVector({ latitude, longitude }, GLOBE_RADIUS * 1.004));
        }
        const geometry = registerGeometry(new THREE.BufferGeometry().setFromPoints(points));
        world.add(new THREE.Line(geometry, gridMaterial));
      }

      const routeMaterial = registerMaterial(
        new THREE.LineBasicMaterial({
          color: 0x171817,
          transparent: true,
          opacity: 0.7,
          depthWrite: false,
        }),
      );
      const routeGeometries: THREE.BufferGeometry[] = [];
      const routeStartedAt = performance.now();
      const moscow = cities.find((city) => city.id === "moscow")!;
      const moscowVector = cityVector(moscow);

      cities
        .filter((city) => city.id !== "moscow")
        .forEach((city) => {
          const routePoints = greatCirclePoints(moscowVector, cityVector(city));
          const geometry = registerGeometry(
            new THREE.BufferGeometry().setFromPoints(routePoints),
          );
          geometry.setDrawRange(0, reducedMotion.matches ? routePoints.length : 0);
      routeGeometries.push(geometry);
          world.add(new THREE.Line(geometry, routeMaterial));
        });

      const handleMotionChange = () => {
        lastFrame = performance.now();
        if (reducedMotion.matches) {
          routeGeometries.forEach((geometry) => {
            geometry.setDrawRange(0, geometry.getAttribute("position").count);
          });
        }
      };
      reducedMotion.addEventListener("change", handleMotionChange);
      removeMotionListener = () => {
        reducedMotion.removeEventListener("change", handleMotionChange);
      };

      const markerCores: THREE.MeshBasicMaterial[] = [];
      const markerHalos: THREE.MeshBasicMaterial[] = [];
      const markerGroups: THREE.Group[] = [];

      vectors.forEach((position) => {
        const marker = new THREE.Group();
        marker.position.copy(position);
        marker.quaternion.setFromUnitVectors(
          new THREE.Vector3(0, 0, 1),
          position.clone().normalize(),
        );

        const coreMaterial = registerMaterial(
          new THREE.MeshBasicMaterial({ color: 0x0b0b0b, depthTest: true }),
        );
        const core = new THREE.Mesh(
          registerGeometry(new THREE.SphereGeometry(0.044, 18, 12)),
          coreMaterial,
        );
        marker.add(core);

        const haloMaterial = registerMaterial(
          new THREE.MeshBasicMaterial({
            color: 0x0b0b0b,
            transparent: true,
            opacity: 0.38,
            side: THREE.DoubleSide,
            depthWrite: false,
          }),
        );
        const halo = new THREE.Mesh(
          registerGeometry(new THREE.RingGeometry(0.074, 0.102, 28)),
          haloMaterial,
        );
        halo.position.z = 0.012;
        marker.add(halo);

        markerCores.push(coreMaterial);
        markerHalos.push(haloMaterial);
        markerGroups.push(marker);
        world.add(marker);
      });

      scene.add(new THREE.HemisphereLight(0xffffff, 0x282a27, 1.35));
      const keyLight = new THREE.DirectionalLight(0xffffff, 2.7);
      keyLight.position.set(-2.5, 3.5, 5.5);
      scene.add(keyLight);
      const rimLight = new THREE.PointLight(0xd7d6d0, 12, 14, 2.2);
      rimLight.position.set(3.5, -1.5, 2.2);
      scene.add(rimLight);

      const resize = () => {
        if (!renderer) return;
        const width = Math.max(1, container.clientWidth);
        const height = Math.max(1, container.clientHeight);
        const pixelRatio = Math.min(window.devicePixelRatio || 1, 1.75);

        renderer.setPixelRatio(pixelRatio);
        renderer.setSize(width, height, false);
        camera.aspect = width / height;
        camera.position.z = camera.aspect < 0.9 ? 7.5 : 6.2;
        camera.updateProjectionMatrix();
      };

      resizeObserver = new ResizeObserver(resize);
      resizeObserver.observe(container);
      resize();

      intersectionObserver = new IntersectionObserver(
        ([entry]) => {
          inViewport = entry.isIntersecting;
        },
        { rootMargin: "20% 0px" },
      );
      intersectionObserver.observe(container);

      const handleVisibility = () => {
        pageVisible = !document.hidden;
        lastFrame = performance.now();
      };
      document.addEventListener("visibilitychange", handleVisibility);
      removeVisibilityListener = () => {
        document.removeEventListener("visibilitychange", handleVisibility);
      };

      let pointerId: number | null = null;
      let lastPointerX = 0;
      let lastPointerY = 0;
      let totalPointerX = 0;
      let totalPointerY = 0;
      let horizontalGesture = false;

      const handlePointerDown = (event: PointerEvent) => {
        if (event.button !== 0 && event.pointerType === "mouse") return;
        pointerId = event.pointerId;
        lastPointerX = event.clientX;
        lastPointerY = event.clientY;
        totalPointerX = 0;
        totalPointerY = 0;
        horizontalGesture = event.pointerType === "mouse";
        idleResumeAtRef.current = performance.now() + 2400;
        canvas.setPointerCapture(event.pointerId);
        canvas.dataset.dragging = "true";
      };

      const handlePointerMove = (event: PointerEvent) => {
        if (pointerId !== event.pointerId) return;
        const deltaX = event.clientX - lastPointerX;
        const deltaY = event.clientY - lastPointerY;
        lastPointerX = event.clientX;
        lastPointerY = event.clientY;
        totalPointerX += deltaX;
        totalPointerY += deltaY;

        if (!horizontalGesture && event.pointerType === "touch") {
          if (Math.hypot(totalPointerX, totalPointerY) < 7) return;
          if (Math.abs(totalPointerY) > Math.abs(totalPointerX)) {
            canvas.releasePointerCapture(event.pointerId);
            canvas.dataset.dragging = "false";
            pointerId = null;
            return;
          }
          horizontalGesture = true;
        }

        if (!horizontalGesture) return;
        if (event.cancelable) event.preventDefault();
        transitionStartedAtRef.current = 0;
        idleResumeAtRef.current = performance.now() + 2400;

        const yaw = new THREE.Quaternion().setFromAxisAngle(
          new THREE.Vector3(0, 1, 0),
          deltaX * 0.006,
        );
        const pitch = new THREE.Quaternion().setFromAxisAngle(
          new THREE.Vector3(1, 0, 0),
          deltaY * 0.004,
        );
        world.quaternion.premultiply(yaw).premultiply(pitch).normalize();
      };

      const handlePointerEnd = (event: PointerEvent) => {
        if (pointerId !== event.pointerId) return;
        if (canvas.hasPointerCapture(event.pointerId)) {
          canvas.releasePointerCapture(event.pointerId);
        }
        canvas.dataset.dragging = "false";
        pointerId = null;
      };

      canvas.addEventListener("pointerdown", handlePointerDown);
      canvas.addEventListener("pointermove", handlePointerMove);
      canvas.addEventListener("pointerup", handlePointerEnd);
      canvas.addEventListener("pointercancel", handlePointerEnd);
      removeInteractionListeners = () => {
        canvas.removeEventListener("pointerdown", handlePointerDown);
        canvas.removeEventListener("pointermove", handlePointerMove);
        canvas.removeEventListener("pointerup", handlePointerEnd);
        canvas.removeEventListener("pointercancel", handlePointerEnd);
      };

      const handleContextLost = (event: Event) => {
        event.preventDefault();
        if (!disposed) setRenderState("fallback");
      };
      const handleContextRestored = () => {
        if (!disposed) setRenderState("ready");
      };
      canvas.addEventListener("webglcontextlost", handleContextLost);
      canvas.addEventListener("webglcontextrestored", handleContextRestored);
      removeContextListeners = () => {
        canvas.removeEventListener("webglcontextlost", handleContextLost);
        canvas.removeEventListener("webglcontextrestored", handleContextRestored);
      };

      const tempPoint = new THREE.Vector3();
      const tempQuaternion = new THREE.Quaternion();
      const yAxis = new THREE.Vector3(0, 1, 0);
      const markerLayouts = cities.map((city, index) => ({
        baseX: 0,
        baseY: 0,
        x: Number.NaN,
        y: Number.NaN,
        resolvedX: 0,
        resolvedY: 0,
        width: Math.max(64, city.city.length * 7 + 36),
        height: 28,
        visible: false,
        index,
      }));

      renderer.setAnimationLoop((time) => {
        if (!renderer || disposed || !inViewport || !pageVisible) return;

        const delta = Math.min((time - lastFrame) / 1000, 0.05);
        lastFrame = time;
        const selectedId = activeIdRef.current;

        if (!reducedMotion.matches) {
          const routeProgress = Math.min(1, Math.max(0, (time - routeStartedAt) / 1500));
          const easedRouteProgress = easeInOutCubic(routeProgress);
          routeGeometries.forEach((geometry, index) => {
            const pointCount = geometry.getAttribute("position").count;
            const localProgress = Math.min(
              1,
              Math.max(0, easedRouteProgress * 1.28 - index * 0.07),
            );
            geometry.setDrawRange(0, Math.ceil(pointCount * localProgress));
          });
        }

        if (reducedMotion.matches && transitionStartedAtRef.current > 0) {
          world.quaternion.copy(targetQuaternionRef.current);
          transitionStartedAtRef.current = 0;
        } else if (transitionStartedAtRef.current > 0) {
          const progress = Math.min((time - transitionStartedAtRef.current) / 1120, 1);
          tempQuaternion.slerpQuaternions(
            startQuaternionRef.current,
            targetQuaternionRef.current,
            easeInOutCubic(progress),
          );
          world.quaternion.copy(tempQuaternion);
          if (progress === 1) transitionStartedAtRef.current = 0;
        } else if (
          !selectedId &&
          !reducedMotion.matches &&
          time >= idleResumeAtRef.current
        ) {
          tempQuaternion.setFromAxisAngle(yAxis, delta * 0.055);
          world.quaternion.premultiply(tempQuaternion).normalize();
        }

        const width = container.clientWidth;
        const height = container.clientHeight;

        vectors.forEach((vector, index) => {
          const markerButton = markerRefs.current[index];
          const layout = markerLayouts[index];
          if (!markerButton) {
            layout.visible = false;
            return;
          }

          tempPoint.copy(vector).applyQuaternion(world.quaternion);
          const isFront = tempPoint.z > 0.06;
          tempPoint.project(camera);
          layout.baseX = (tempPoint.x * 0.5 + 0.5) * width;
          layout.baseY = (-tempPoint.y * 0.5 + 0.5) * height;
          layout.visible = isFront;

          if (markerButton.offsetWidth > 0 && layout.width !== markerButton.offsetWidth) {
            layout.width = markerButton.offsetWidth;
            layout.height = markerButton.offsetHeight;
          }

          const radialX = layout.baseX - width / 2;
          const radialY = layout.baseY - height / 2;
          const radialLength = Math.max(Math.hypot(radialX, radialY), 1);
          const scatterAngle = index * 2.3999632297;
          const radialPush = width < 520 ? 42 : 52;
          const scatterPush = width < 520 ? 25 : 31;
          layout.resolvedX =
            layout.baseX +
            (radialX / radialLength) * radialPush +
            Math.cos(scatterAngle) * scatterPush;
          layout.resolvedY =
            layout.baseY +
            (radialY / radialLength) * radialPush +
            Math.sin(scatterAngle) * scatterPush;

          const isActive = cities[index].id === selectedId;
          markerCores[index].color.setHex(0x090909);
          markerHalos[index].color.setHex(0x090909);
          markerHalos[index].opacity = isActive ? 0.72 : 0.32;
          const targetScale = isActive ? 1.48 : 1;
          markerGroups[index].scale.setScalar(
            THREE.MathUtils.lerp(
              markerGroups[index].scale.x,
              targetScale,
              Math.min(1, delta * 9),
            ),
          );
        });

        const visibleLayouts = markerLayouts.filter((layout) => layout.visible);
        for (let iteration = 0; iteration < 12; iteration += 1) {
          for (let firstIndex = 0; firstIndex < visibleLayouts.length; firstIndex += 1) {
            for (
              let secondIndex = firstIndex + 1;
              secondIndex < visibleLayouts.length;
              secondIndex += 1
            ) {
              const first = visibleLayouts[firstIndex];
              const second = visibleLayouts[secondIndex];
              const deltaX = second.resolvedX - first.resolvedX || 0.01;
              const deltaY = second.resolvedY - first.resolvedY || 0.01;
              const overlapX =
                (first.width + second.width) / 2 + 14 - Math.abs(deltaX);
              const overlapY =
                (first.height + second.height) / 2 + 12 - Math.abs(deltaY);

              if (overlapX <= 0 || overlapY <= 0) continue;

              const firstIsActive = cities[first.index].id === selectedId;
              const secondIsActive = cities[second.index].id === selectedId;
              const firstWeight = firstIsActive ? 0.22 : secondIsActive ? 0.78 : 0.5;
              const secondWeight = 1 - firstWeight;

              if (overlapX < overlapY) {
                const direction = Math.sign(deltaX) || 1;
                first.resolvedX -= direction * overlapX * firstWeight;
                second.resolvedX += direction * overlapX * secondWeight;
              } else {
                const direction = Math.sign(deltaY) || (second.index % 2 === 0 ? 1 : -1);
                first.resolvedY -= direction * overlapY * firstWeight;
                second.resolvedY += direction * overlapY * secondWeight;
              }
            }
          }
        }

        markerLayouts.forEach((layout, index) => {
          const markerButton = markerRefs.current[index];
          const leaderLine = leaderLineRefs.current[index];
          if (!markerButton) return;

          if (layout.visible) {
            const maxDistance = width < 520 ? 132 : 152;
            const fromBaseX = layout.resolvedX - layout.baseX;
            const fromBaseY = layout.resolvedY - layout.baseY;
            const fromBaseLength = Math.max(Math.hypot(fromBaseX, fromBaseY), 1);
            if (fromBaseLength > maxDistance) {
              layout.resolvedX = layout.baseX + (fromBaseX / fromBaseLength) * maxDistance;
              layout.resolvedY = layout.baseY + (fromBaseY / fromBaseLength) * maxDistance;
            }

            layout.resolvedX = THREE.MathUtils.clamp(
              layout.resolvedX,
              layout.width / 2 + 8,
              width - layout.width / 2 - 8,
            );
            layout.resolvedY = THREE.MathUtils.clamp(
              layout.resolvedY,
              layout.height / 2 + 8,
              height - layout.height / 2 - 8,
            );

            const smoothing = reducedMotion.matches ? 1 : Math.min(1, delta * 11);
            layout.x = Number.isFinite(layout.x)
              ? THREE.MathUtils.lerp(layout.x, layout.resolvedX, smoothing)
              : layout.resolvedX;
            layout.y = Number.isFinite(layout.y)
              ? THREE.MathUtils.lerp(layout.y, layout.resolvedY, smoothing)
              : layout.resolvedY;

            markerButton.style.setProperty("--marker-x", `${layout.x}px`);
            markerButton.style.setProperty("--marker-y", `${layout.y}px`);
            markerButton.style.opacity = "1";
            markerButton.style.pointerEvents = "auto";

            if (leaderLine) {
              leaderLine.setAttribute("x1", `${(layout.baseX / width) * 100}%`);
              leaderLine.setAttribute("y1", `${(layout.baseY / height) * 100}%`);
              leaderLine.setAttribute("x2", `${(layout.x / width) * 100}%`);
              leaderLine.setAttribute("y2", `${(layout.y / height) * 100}%`);
              leaderLine.style.opacity = "1";
            }
          } else {
            markerButton.style.opacity = "0";
            markerButton.style.pointerEvents = "none";
            if (leaderLine) leaderLine.style.opacity = "0";
          }
        });

        renderer.render(scene, camera);
      });

    } catch (error) {
      console.warn("Interactive globe could not be initialized", error);
      window.requestAnimationFrame(() => {
        if (!disposed) setRenderState("fallback");
      });
    }

    return () => {
      disposed = true;
      removeVisibilityListener();
      removeInteractionListeners();
      removeContextListeners();
      removeMotionListener();
      dispose();
    };
  }, []);

  return (
    <div
      className="international-globe"
      data-render-state={renderState}
      ref={containerRef}
    >
      <canvas className="international-globe-canvas" ref={canvasRef} aria-hidden="true" />
      <div className="international-globe-fallback" aria-hidden="true" />

      <svg
        className="international-globe-leaders"
        aria-hidden="true"
      >
        {cities.map((city, index) => (
          <line
            key={city.id}
            ref={(node) => {
              leaderLineRefs.current[index] = node;
            }}
          />
        ))}
      </svg>

      <div className="international-globe-markers">
        {cities.map((city, index) => (
          <button
            className="international-globe-marker"
            type="button"
            key={city.id}
            data-city={city.id}
            ref={(node) => {
              markerRefs.current[index] = node;
            }}
            aria-hidden="true"
            tabIndex={-1}
            data-active={activeId === city.id}
            onClick={() => onSelect(city.id)}
          >
            <span aria-hidden="true" />
            <strong>{city.city}</strong>
          </button>
        ))}
      </div>

      {renderState === "loading" && (
        <p className="international-globe-loading">Готовим интерактивный глобус…</p>
      )}
    </div>
  );
}

export function InternationalSection() {
  const [activeId, setActiveId] = useState<string | null>(null);
  const globeWrapRef = useRef<HTMLDivElement>(null);
  const cardRef = useRef<HTMLElement>(null);
  const citySelectorRef = useRef<HTMLDivElement>(null);
  const activeCity = cities.find((city) => city.id === activeId) ?? null;

  const handleSelect = (cityId: string) => {
    setActiveId((current) => (current === cityId ? null : cityId));
  };

  const handleReturnToGlobe = () => {
    setActiveId(null);
    window.requestAnimationFrame(() => {
      if (!window.matchMedia("(max-width: 48rem)").matches) return;

      citySelectorRef.current?.scrollTo({ left: 0, behavior: "auto" });
      scrollToMobilePanel(globeWrapRef.current);
    });
  };

  useEffect(() => {
    if (!activeCity || !window.matchMedia("(max-width: 48rem)").matches) return;

    let secondFrame = 0;
    const firstFrame = window.requestAnimationFrame(() => {
      secondFrame = window.requestAnimationFrame(() => {
        const card = cardRef.current;
        card?.focus({ preventScroll: true });
        scrollToMobilePanel(card);
      });
    });

    return () => {
      window.cancelAnimationFrame(firstFrame);
      window.cancelAnimationFrame(secondFrame);
    };
  }, [activeCity]);

  return (
    <section
      className={`international-story${activeCity ? " has-selection" : ""}`}
      id="international"
      aria-labelledby="international-title"
    >
      <div className="section-label international-story-label">
        <span>международный опыт и образование</span>
        <span>07</span>
      </div>

      <header className="international-story-heading">
        <h2 id="international-title">
          <span className="international-story-title-wide">Пять стран — один язык</span>
          <span className="international-story-title-wide">профессионального развития</span>
          <span className="international-story-title-mobile">Профессиональное</span>
          <span className="international-story-title-mobile">развитие</span>
        </h2>
      </header>

      <div className="international-story-stage">
        <div className="international-story-globe-wrap" ref={globeWrapRef}>
          <InternationalGlobe activeId={activeId} onSelect={handleSelect} />
        </div>

        <aside
          className="international-story-card"
          ref={cardRef}
          tabIndex={-1}
          aria-live="polite"
          aria-hidden={!activeCity}
        >
          {activeCity && (
            <article key={activeCity.id}>
              <button
                type="button"
                className="international-story-back"
                onClick={handleReturnToGlobe}
                aria-label="Вернуться к глобусу"
              >
                <i aria-hidden="true" />
              </button>
              <div
                className={`international-story-photo international-story-photo-${activeCity.id} has-image`}
              >
                <Image
                  className="international-story-photo-image"
                  src={activeCity.image.src}
                  alt={activeCity.image.alt}
                  fill
                  loading="eager"
                  sizes="(max-width: 48rem) 100vw, 37vw"
                  style={{ objectPosition: activeCity.image.position }}
                />
                <span>{activeCity.code}</span>
                <p>Фото · {activeCity.latin}</p>
              </div>

              <div className="international-story-card-copy">
                <div className="international-story-card-heading">
                  <p>{activeCity.country}</p>
                  <h3>{activeCity.city}</h3>
                </div>
                <button
                  type="button"
                  className="international-story-close"
                  onClick={handleReturnToGlobe}
                  aria-label="Закрыть карточку и вернуть глобус в центр"
                >
                  <span aria-hidden="true">×</span>
                </button>

                <ul>
                  {activeCity.details.map((detail) => (
                    <li key={`${detail.meta}-${detail.title}`}>
                      <i className="international-story-list-arrow" aria-hidden="true" />
                      <span className="international-story-detail-copy">
                        <span className="international-story-detail-meta">{detail.meta}</span>
                        <strong className="international-story-detail-title">
                          {detail.title}
                        </strong>
                        {detail.text && (
                          <span className="international-story-detail-text">{detail.text}</span>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </article>
          )}
        </aside>

        <div
          className="international-story-cities"
          ref={citySelectorRef}
          role="group"
          aria-label="Выбор города"
        >
          <div className="international-story-cities-track">
            {cities.map((city, index) => (
              <button
                type="button"
                key={city.id}
                aria-pressed={activeId === city.id}
                onClick={() => handleSelect(city.id)}
              >
                <span>{index === 0 ? "00" : String(index).padStart(2, "0")}</span>
                <strong>{city.city}</strong>
              </button>
            ))}
          </div>
        </div>

        <p className="international-story-hint" aria-hidden={Boolean(activeCity)}>
          Вращайте глобус или выберите город, чтобы раскрыть опыт
        </p>
      </div>
    </section>
  );
}

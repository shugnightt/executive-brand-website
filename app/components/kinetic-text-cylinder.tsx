"use client";

import { useEffect, useRef, useState } from "react";
import {
  ACESFilmicToneMapping,
  AmbientLight,
  BufferGeometry,
  CanvasTexture,
  Color,
  FrontSide,
  Group,
  LinearFilter,
  LinearMipmapLinearFilter,
  Material,
  MathUtils,
  Mesh,
  MeshStandardMaterial,
  PerspectiveCamera,
  PlaneGeometry,
  PointLight,
  Scene,
  SpotLight,
  SRGBColorSpace,
  Texture,
  Uniform,
  Vector3,
  WebGLRenderer,
} from "three";
import { TextGeometry } from "three/examples/jsm/geometries/TextGeometry.js";
import {
  FontLoader,
  type FontData,
} from "three/examples/jsm/loaders/FontLoader.js";
import helvetikerFontData from "three.regular.helvetiker";

export type KineticMetric = {
  value: string;
  label: string;
};

type KineticTextCylinderProps = {
  metrics: readonly KineticMetric[];
};

type CylinderFadeUniforms = {
  center: Uniform<Vector3>;
  axis: Uniform<Vector3>;
};

const BACKGROUND = 0x050505;
const FULL_CIRCLE = Math.PI * 2;
const CYLINDER_RADIUS = 5.225;
const VALUE_CURVE_RADIUS = 7.25;
const MAX_VALUE_WIDTH = 5.25;
const ROTATION_SPEED = 0.1566;
const FADE_START = 0.309016994;
const FADE_END = 0.669130606;

function bendAroundCylinder(geometry: BufferGeometry, radius: number) {
  const positions = geometry.getAttribute("position");

  for (let index = 0; index < positions.count; index += 1) {
    const x = positions.getX(index);
    const y = positions.getY(index);
    const z = positions.getZ(index);
    const angle = x / radius;
    const radialDistance = radius + z;

    positions.setXYZ(
      index,
      Math.sin(angle) * radialDistance,
      y,
      Math.cos(angle) * radialDistance - radius,
    );
  }

  positions.needsUpdate = true;
  geometry.computeVertexNormals();
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
}

function centerAndFitGeometry(geometry: BufferGeometry, maxWidth: number) {
  geometry.computeBoundingBox();
  const initialBounds = geometry.boundingBox;
  if (!initialBounds) return;

  const initialWidth = initialBounds.max.x - initialBounds.min.x;
  const scale = initialWidth > maxWidth ? maxWidth / initialWidth : 1;
  geometry.scale(scale, scale, scale);
  geometry.computeBoundingBox();

  const fittedBounds = geometry.boundingBox;
  if (!fittedBounds) return;

  geometry.translate(
    -(fittedBounds.min.x + fittedBounds.max.x) / 2,
    -(fittedBounds.min.y + fittedBounds.max.y) / 2,
    0,
  );
}

function wrapCanvasLabel(
  context: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
) {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let currentLine = "";

  for (const word of words) {
    const candidate = currentLine ? `${currentLine} ${word}` : word;

    if (currentLine && context.measureText(candidate).width > maxWidth) {
      lines.push(currentLine);
      currentLine = word;
    } else {
      currentLine = candidate;
    }
  }

  if (currentLine) lines.push(currentLine);
  return lines.slice(0, 3);
}

function createLabelTexture(
  label: string,
  renderer: WebGLRenderer,
  textures: Set<Texture>,
) {
  const canvas = document.createElement("canvas");
  canvas.width = 2048;
  canvas.height = 448;

  const context = canvas.getContext("2d");
  if (!context) throw new Error("Canvas 2D context is unavailable");

  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = "#d8d8d2";
  context.font = '500 72px Satoshi, "Manrope Variable", "Helvetica Neue", Arial, sans-serif';
  context.letterSpacing = "5px";
  context.textAlign = "center";
  context.textBaseline = "middle";

  const lines = wrapCanvasLabel(context, label.toUpperCase(), 1800);
  const lineHeight = 92;
  const firstLineY = canvas.height / 2 - ((lines.length - 1) * lineHeight) / 2;

  lines.forEach((line, lineIndex) => {
    context.fillText(line, canvas.width / 2, firstLineY + lineIndex * lineHeight);
  });

  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = Math.min(renderer.capabilities.getMaxAnisotropy(), 16);
  texture.minFilter = LinearMipmapLinearFilter;
  texture.magFilter = LinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  textures.add(texture);

  return texture;
}

function applyCylinderFade(
  material: MeshStandardMaterial,
  uniforms: CylinderFadeUniforms,
  programKey: string,
) {
  material.transparent = true;
  material.depthWrite = false;
  material.depthTest = true;
  material.side = FrontSide;

  material.onBeforeCompile = (shader) => {
    shader.uniforms.uCylinderCenter = uniforms.center;
    shader.uniforms.uCylinderAxis = uniforms.axis;
    shader.uniforms.uFadeStart = { value: FADE_START };
    shader.uniforms.uFadeEnd = { value: FADE_END };

    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
varying vec3 vFadeWorldPosition;`,
      )
      .replace(
        "#include <worldpos_vertex>",
        `#include <worldpos_vertex>
vFadeWorldPosition = (modelMatrix * vec4(transformed, 1.0)).xyz;`,
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
uniform vec3 uCylinderCenter;
uniform vec3 uCylinderAxis;
uniform float uFadeStart;
uniform float uFadeEnd;
varying vec3 vFadeWorldPosition;`,
      )
      .replace(
        "#include <opaque_fragment>",
        `vec3 cylinderAxis = normalize(uCylinderAxis);
vec3 vertexRadial = vFadeWorldPosition - uCylinderCenter;
vertexRadial -= cylinderAxis * dot(vertexRadial, cylinderAxis);
vec3 cameraRadial = cameraPosition - uCylinderCenter;
cameraRadial -= cylinderAxis * dot(cameraRadial, cylinderAxis);
float vertexLength = max(dot(vertexRadial, vertexRadial), 0.000001);
float cameraLength = max(dot(cameraRadial, cameraRadial), 0.000001);
float frontFacing = dot(
  vertexRadial * inversesqrt(vertexLength),
  cameraRadial * inversesqrt(cameraLength)
);
float cylinderFade = smoothstep(uFadeStart, uFadeEnd, frontFacing);
diffuseColor.rgb *= mix(0.06, 1.0, cylinderFade);
diffuseColor.a *= cylinderFade;
if (diffuseColor.a < 0.002) discard;
#include <opaque_fragment>`,
      );
  };

  material.customProgramCacheKey = () => `kinetic-cylinder-fade-${programKey}-v1`;
}

function createValueGeometry(value: string, font: ReturnType<FontLoader["parse"]>) {
  const geometry = new TextGeometry(value, {
    font,
    size: 1.5,
    depth: 0.2,
    curveSegments: 18,
    bevelEnabled: true,
    bevelThickness: 0.035,
    bevelSize: 0.022,
    bevelOffset: 0,
    bevelSegments: 5,
  });

  centerAndFitGeometry(geometry, MAX_VALUE_WIDTH);
  bendAroundCylinder(geometry, VALUE_CURVE_RADIUS);
  return geometry;
}

function createLabelGeometry() {
  const geometry = new PlaneGeometry(5.15, 1.12, 40, 1);
  bendAroundCylinder(geometry, VALUE_CURVE_RADIUS);
  return geometry;
}

export function KineticTextCylinder({ metrics }: KineticTextCylinderProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [renderState, setRenderState] = useState<"loading" | "ready" | "fallback">(
    "loading",
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    let disposed = false;
    let renderer: WebGLRenderer | null = null;
    let resizeObserver: ResizeObserver | null = null;
    let intersectionObserver: IntersectionObserver | null = null;
    let running = false;
    let inViewport = true;
    let lastFrameTime = performance.now();
    let activePointerId: number | null = null;
    let lastPointerX = 0;
    let lastPointerTime = 0;
    let dragVelocity = 0;
    let resizeFrame = 0;
    let settledResizeTimer = 0;
    let orientationResizeTimer = 0;

    const geometries = new Set<BufferGeometry>();
    const materials = new Set<Material>();
    const textures = new Set<Texture>();
    const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");

    const disposeResources = () => {
      renderer?.setAnimationLoop(null);
      geometries.forEach((geometry) => geometry.dispose());
      materials.forEach((material) => material.dispose());
      textures.forEach((texture) => texture.dispose());
      geometries.clear();
      materials.clear();
      textures.clear();
      renderer?.dispose();
      renderer = null;
    };

    const boot = async () => {
      try {
        if (document.fonts?.ready) await document.fonts.ready;
        if (disposed) return;

        renderer = new WebGLRenderer({
          canvas,
          antialias: true,
          alpha: false,
          powerPreference: "high-performance",
        });
        renderer.setClearColor(BACKGROUND, 1);
        renderer.outputColorSpace = SRGBColorSpace;
        renderer.toneMapping = ACESFilmicToneMapping;
        renderer.toneMappingExposure = 1.08;
        renderer.shadowMap.enabled = false;

        const scene = new Scene();
        scene.background = new Color(BACKGROUND);

        const camera = new PerspectiveCamera(31, 1, 0.1, 60);
        camera.position.set(0, 0, 13.5);

        const tiltGroup = new Group();
        const spinnerGroup = new Group();
        tiltGroup.add(spinnerGroup);
        scene.add(tiltGroup);

        const fadeUniforms: CylinderFadeUniforms = {
          center: new Uniform(new Vector3()),
          axis: new Uniform(new Vector3(0, 1, 0)),
        };

        const valueMaterial = new MeshStandardMaterial({
          color: 0xeeeede,
          metalness: 0.16,
          roughness: 0.3,
        });
        applyCylinderFade(valueMaterial, fadeUniforms, "value");
        materials.add(valueMaterial);

        const font = new FontLoader().parse(helvetikerFontData as FontData);
        const metricItems = metrics;

        metricItems.forEach((metric, metricIndex) => {
          const angle = (metricIndex / metricItems.length) * FULL_CIRCLE;
          const metricGroup = new Group();
          metricGroup.position.set(
            Math.sin(angle) * CYLINDER_RADIUS,
            0,
            Math.cos(angle) * CYLINDER_RADIUS,
          );
          metricGroup.rotation.y = angle;

          const valueGeometry = createValueGeometry(metric.value, font);
          geometries.add(valueGeometry);
          const valueMesh = new Mesh(valueGeometry, valueMaterial);
          valueMesh.position.y = 0.38;
          metricGroup.add(valueMesh);

          const labelTexture = createLabelTexture(metric.label, renderer!, textures);
          const labelMaterial = new MeshStandardMaterial({
            color: 0xffffff,
            map: labelTexture,
            transparent: true,
            metalness: 0,
            roughness: 0.72,
          });
          applyCylinderFade(labelMaterial, fadeUniforms, `label-${metricIndex}`);
          materials.add(labelMaterial);

          const labelGeometry = createLabelGeometry();
          geometries.add(labelGeometry);
          const labelMesh = new Mesh(labelGeometry, labelMaterial);
          labelMesh.position.set(0, -1.08, 0.025);
          metricGroup.add(labelMesh);

          spinnerGroup.add(metricGroup);
        });

        const ambient = new AmbientLight(0xffffff, 0.08);
        scene.add(ambient);

        const keyLight = new SpotLight(
          0xffffff,
          760,
          16,
          Math.PI * 0.28,
          0.78,
          3.4,
        );
        keyLight.position.set(2.8, 3.4, 9.2);
        keyLight.target.position.set(0, 0, 0);
        scene.add(keyLight, keyLight.target);

        const fillLight = new PointLight(0xcbd4ff, 95, 11, 3.6);
        fillLight.position.set(-4.2, -2.2, 7.4);
        scene.add(fillLight);

        const edgeLight = new PointLight(0xffdfc2, 65, 9, 4);
        edgeLight.position.set(4.5, 2.7, 4.8);
        scene.add(edgeLight);

        const cylinderCenter = fadeUniforms.center.value;
        const cylinderAxis = fadeUniforms.axis.value;
        const updateFadeReference = () => {
          tiltGroup.updateMatrixWorld(true);
          cylinderCenter.setFromMatrixPosition(tiltGroup.matrixWorld);
          cylinderAxis.set(0, 1, 0).transformDirection(tiltGroup.matrixWorld);
        };

        const renderOnce = () => {
          if (!renderer) return;
          updateFadeReference();
          camera.lookAt(0, camera.position.y, 0);
          renderer.render(scene, camera);
        };

        const endDrag = (pointerId?: number) => {
          if (activePointerId === null) return;
          if (pointerId !== undefined && pointerId !== activePointerId) return;

          if (container.hasPointerCapture(activePointerId)) {
            container.releasePointerCapture(activePointerId);
          }
          activePointerId = null;
          delete container.dataset.dragging;
          if (motionPreference.matches) dragVelocity = 0;
        };

        const handlePointerDown = (event: PointerEvent) => {
          if (event.pointerType === "mouse" && event.button !== 0) return;
          activePointerId = event.pointerId;
          lastPointerX = event.clientX;
          lastPointerTime = performance.now();
          dragVelocity = 0;
          container.dataset.dragging = "true";
          container.setPointerCapture(event.pointerId);
        };

        const handlePointerMove = (event: PointerEvent) => {
          if (event.pointerId !== activePointerId) return;

          const now = performance.now();
          const elapsed = Math.max((now - lastPointerTime) / 1000, 1 / 120);
          const deltaRotation = (event.clientX - lastPointerX) * 0.0052;
          spinnerGroup.rotation.y =
            (spinnerGroup.rotation.y + deltaRotation) % FULL_CIRCLE;

          const sampledVelocity = MathUtils.clamp(
            deltaRotation / elapsed,
            -0.65,
            0.65,
          );
          dragVelocity = MathUtils.lerp(dragVelocity, sampledVelocity, 0.28);
          lastPointerX = event.clientX;
          lastPointerTime = now;
          renderOnce();
        };

        const handlePointerUp = (event: PointerEvent) => endDrag(event.pointerId);

        const handleKeyDown = (event: KeyboardEvent) => {
          if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
          event.preventDefault();
          dragVelocity = 0;
          spinnerGroup.rotation.y =
            (spinnerGroup.rotation.y + (event.key === "ArrowLeft" ? 0.18 : -0.18)) %
            FULL_CIRCLE;
          renderOnce();
        };

        const animate = (time: number) => {
          if (!renderer) return;
          const delta = Math.min(Math.max((time - lastFrameTime) / 1000, 0), 0.05);
          lastFrameTime = time;

          if (activePointerId === null) {
            spinnerGroup.rotation.y =
              (spinnerGroup.rotation.y + (-ROTATION_SPEED + dragVelocity) * delta) %
              FULL_CIRCLE;
            dragVelocity *= Math.exp(-4.2 * delta);
            if (Math.abs(dragVelocity) < 0.002) dragVelocity = 0;
          }

          renderOnce();
        };

        const updateAnimationLoop = () => {
          if (!renderer) return;
          const shouldRun =
            inViewport && !document.hidden && !motionPreference.matches && !disposed;

          if (shouldRun && !running) {
            running = true;
            lastFrameTime = performance.now();
            renderer.setAnimationLoop(animate);
          } else if (!shouldRun && running) {
            running = false;
            renderer.setAnimationLoop(null);
            renderOnce();
          } else if (!shouldRun) {
            renderOnce();
          }
        };

        const resize = () => {
          if (!renderer) return;
          const bounds = container.getBoundingClientRect();
          const width = Math.max(1, Math.round(bounds.width));
          const height = Math.max(1, Math.round(bounds.height));
          if (width < 96 || height < 96) return;
          const aspect = width / height;

          renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
          renderer.setSize(width, height, false);
          camera.aspect = aspect;
          camera.position.z = aspect < 0.72 ? 15.35 : aspect < 1.2 ? 14.75 : 13.5;
          camera.position.y = width < 520 ? 0 : aspect < 0.95 ? -0.5 : 0;
          camera.updateProjectionMatrix();

          const widthScale = width < 430 ? 0.9 : width < 700 ? 0.94 : 1;
          const compactHeightScale = MathUtils.clamp(260 / height, 1, 1.55);
          const scale = Math.min(widthScale * compactHeightScale, 1.2);
          tiltGroup.scale.setScalar(scale);
          renderOnce();
        };

        const scheduleResize = () => {
          window.cancelAnimationFrame(resizeFrame);
          resizeFrame = window.requestAnimationFrame(() => {
            resizeFrame = window.requestAnimationFrame(resize);
          });
        };

        const handleLayoutResize = () => {
          scheduleResize();
          window.clearTimeout(settledResizeTimer);
          settledResizeTimer = window.setTimeout(scheduleResize, 360);
        };

        const handleOrientationChange = () => {
          handleLayoutResize();
          window.clearTimeout(orientationResizeTimer);
          orientationResizeTimer = window.setTimeout(scheduleResize, 720);
        };

        const handleVisibility = () => updateAnimationLoop();
        const handleMotionPreference = () => updateAnimationLoop();

        const handleContextLost = (event: Event) => {
          event.preventDefault();
          renderer?.setAnimationLoop(null);
          running = false;
          if (!disposed) setRenderState("fallback");
        };

        resize();
        await renderer.compileAsync(scene, camera);
        if (disposed) return undefined;

        resizeObserver = new ResizeObserver(scheduleResize);
        resizeObserver.observe(container);

        intersectionObserver = new IntersectionObserver(
          ([entry]) => {
            inViewport = entry.isIntersecting;
            updateAnimationLoop();
          },
          { rootMargin: "12% 0px", threshold: 0.01 },
        );
        intersectionObserver.observe(container);

        window.addEventListener("resize", handleLayoutResize, { passive: true });
        window.addEventListener("orientationchange", handleOrientationChange, {
          passive: true,
        });
        window.visualViewport?.addEventListener("resize", handleLayoutResize, {
          passive: true,
        });
        document.addEventListener("visibilitychange", handleVisibility);
        motionPreference.addEventListener("change", handleMotionPreference);
        canvas.addEventListener("webglcontextlost", handleContextLost);
        container.addEventListener("pointerdown", handlePointerDown);
        container.addEventListener("pointermove", handlePointerMove);
        container.addEventListener("pointerup", handlePointerUp);
        container.addEventListener("pointercancel", handlePointerUp);
        container.addEventListener("keydown", handleKeyDown);

        updateAnimationLoop();
        if (!disposed) setRenderState("ready");

        return () => {
          window.removeEventListener("resize", handleLayoutResize);
          window.removeEventListener("orientationchange", handleOrientationChange);
          window.visualViewport?.removeEventListener("resize", handleLayoutResize);
          window.cancelAnimationFrame(resizeFrame);
          window.clearTimeout(settledResizeTimer);
          window.clearTimeout(orientationResizeTimer);
          document.removeEventListener("visibilitychange", handleVisibility);
          motionPreference.removeEventListener("change", handleMotionPreference);
          canvas.removeEventListener("webglcontextlost", handleContextLost);
          container.removeEventListener("pointerdown", handlePointerDown);
          container.removeEventListener("pointermove", handlePointerMove);
          container.removeEventListener("pointerup", handlePointerUp);
          container.removeEventListener("pointercancel", handlePointerUp);
          container.removeEventListener("keydown", handleKeyDown);
          endDrag();
        };
      } catch {
        disposeResources();
        if (!disposed) setRenderState("fallback");
        return undefined;
      }
    };

    let removeRuntimeListeners: (() => void) | undefined;
    void boot().then((removeListeners) => {
      if (disposed) {
        removeListeners?.();
      } else {
        removeRuntimeListeners = removeListeners;
      }
    });

    return () => {
      disposed = true;
      removeRuntimeListeners?.();
      resizeObserver?.disconnect();
      intersectionObserver?.disconnect();
      disposeResources();
    };
  }, [metrics]);

  return (
    <div
      ref={containerRef}
      className="profile-story-cylinder"
      data-render-state={renderState}
      role="group"
      aria-label="Показатели масштаба. Перетаскивайте по горизонтали или используйте стрелки, чтобы вращать."
      tabIndex={0}
    >
      <canvas ref={canvasRef} className="profile-story-cylinder-canvas" aria-hidden="true" />

      <div className="profile-story-cylinder-fallback" aria-hidden="true">
        <strong>{metrics[0]?.value}</strong>
        <span>{metrics[0]?.label}</span>
      </div>

      <ol className="profile-story-metrics-accessible" aria-label="Масштаб деятельности">
        {metrics.map((metric) => (
          <li key={`${metric.value}-${metric.label}`}>
            <strong>{metric.value}</strong> {metric.label}
          </li>
        ))}
      </ol>
    </div>
  );
}

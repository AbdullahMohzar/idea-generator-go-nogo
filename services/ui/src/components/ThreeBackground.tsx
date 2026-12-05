import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { useTheme } from "../theme/ThemeContext";

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function ThreeBackground() {
  const { theme, enable3D } = useTheme();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [webglReady, setWebglReady] = useState(true);

  const colorsRef = useRef(theme.scene);
  colorsRef.current = theme.scene;

  const sceneMaterialsRef = useRef<{
    primary: THREE.MeshBasicMaterial;
    secondary: THREE.MeshBasicMaterial;
    ring: THREE.MeshBasicMaterial;
    particles: THREE.PointsMaterial;
    renderer: THREE.WebGLRenderer;
  } | null>(null);

  useEffect(() => {
    const mats = sceneMaterialsRef.current;
    if (!mats) return;
    mats.primary.color.setHex(theme.scene.primaryMesh);
    mats.secondary.color.setHex(theme.scene.secondaryMesh);
    mats.ring.color.setHex(theme.scene.ring);
    mats.particles.color.setHex(theme.scene.particles);
    mats.renderer.setClearColor(theme.scene.bg, 0);
  }, [theme]);

  useEffect(() => {
    if (!enable3D || prefersReducedMotion()) {
      return;
    }
    const canvas = canvasRef.current;
    if (!canvas) return;

    let renderer: THREE.WebGLRenderer;
    try {
      const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");
      if (!gl) {
        setWebglReady(false);
        return;
      }
      renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    } catch {
      setWebglReady(false);
      return;
    }

    setWebglReady(true);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.setSize(window.innerWidth, window.innerHeight);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(
      55,
      window.innerWidth / Math.max(1, window.innerHeight),
      0.1,
      100,
    );
    camera.position.z = 8.2;

    const colors = colorsRef.current;
    const outerGeo = new THREE.IcosahedronGeometry(2.25, 1);
    const outerMat = new THREE.MeshBasicMaterial({
      color: colors.primaryMesh,
      wireframe: true,
      transparent: true,
      opacity: 0.28,
    });
    const outerMesh = new THREE.Mesh(outerGeo, outerMat);

    const innerGeo = new THREE.OctahedronGeometry(1.18, 0);
    const innerMat = new THREE.MeshBasicMaterial({
      color: colors.secondaryMesh,
      wireframe: true,
      transparent: true,
      opacity: 0.36,
    });
    const innerMesh = new THREE.Mesh(innerGeo, innerMat);

    const ringGeo = new THREE.TorusGeometry(3.35, 0.02, 12, 84);
    const ringMat = new THREE.MeshBasicMaterial({
      color: colors.ring,
      transparent: true,
      opacity: 0.32,
    });
    const ringMesh = new THREE.Mesh(ringGeo, ringMat);
    ringMesh.rotation.x = Math.PI * 0.36;

    const coreGroup = new THREE.Group();
    coreGroup.position.set(2.3, 0.2, 0);
    coreGroup.add(outerMesh, innerMesh, ringMesh);
    scene.add(coreGroup);

    const count = 420;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const idx = i * 3;
      positions[idx] = (Math.random() - 0.5) * 18;
      positions[idx + 1] = (Math.random() - 0.5) * 12;
      positions[idx + 2] = (Math.random() - 0.5) * 12;
    }
    const particleGeo = new THREE.BufferGeometry();
    particleGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    const particleMat = new THREE.PointsMaterial({
      color: colors.particles,
      size: 0.06,
      transparent: true,
      opacity: 0.68,
    });
    const particles = new THREE.Points(particleGeo, particleMat);
    scene.add(particles);

    sceneMaterialsRef.current = {
      primary: outerMat,
      secondary: innerMat,
      ring: ringMat,
      particles: particleMat,
      renderer,
    };

    let targetX = 0;
    let targetY = 0;
    function onPointerMove(e: PointerEvent) {
      targetX = (e.clientX / Math.max(1, window.innerWidth) - 0.5) * 0.8;
      targetY = (e.clientY / Math.max(1, window.innerHeight) - 0.5) * 0.6;
    }

    function onResize() {
      const w = window.innerWidth;
      const h = Math.max(1, window.innerHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    }

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const clock = new THREE.Clock();

    function animate() {
      rafId = window.requestAnimationFrame(animate);
      const t = clock.getElapsedTime();
      outerMesh.rotation.y = t * 0.16;
      outerMesh.rotation.x = t * 0.09;
      innerMesh.rotation.y = -t * 0.24;
      ringMesh.rotation.z = t * 0.12;
      particles.rotation.y = t * 0.03;

      camera.position.x += (targetX - camera.position.x) * 0.04;
      camera.position.y += (-targetY - camera.position.y) * 0.04;
      camera.lookAt(0, 0, 0);
      renderer.render(scene, camera);
    }
    animate();

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("resize", onResize);
      sceneMaterialsRef.current = null;
      outerGeo.dispose();
      outerMat.dispose();
      innerGeo.dispose();
      innerMat.dispose();
      ringGeo.dispose();
      ringMat.dispose();
      particleGeo.dispose();
      particleMat.dispose();
      renderer.dispose();
    };
  }, [enable3D]);

  if (!enable3D || !webglReady) {
    return <div className="aurora-fallback" aria-hidden="true" data-testid="three-bg-fallback" />;
  }

  return (
    <canvas
      ref={canvasRef}
      className="three-bg-canvas"
      role="presentation"
      data-testid="three-bg"
    />
  );
}

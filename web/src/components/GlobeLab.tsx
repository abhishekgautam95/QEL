import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { Compass, FileText, Gem, Key, Pause, Play, Satellite, ShieldAlert } from 'lucide-react';
import { HubNode, QuantumAsset, QuantumChannel } from '../types';

interface ProjectedHub {
  id: string;
  x: number;
  y: number;
  front: boolean;
}

interface GlobeLabProps {
  nodes: HubNode[];
  assets: QuantumAsset[];
  channels: QuantumChannel[];
  activeSwapPath?: string[];
  eveMode: boolean;
  selectedAssetId: string | null;
  pulseKey: { id: number; tone: 'quantum' | 'ok' | 'warn' | 'eve' } | null;
  onSelectAsset: (assetId: string | null) => void;
  onRouteAsset: (assetId: string, fromNodeId: string, toNodeId: string) => void;
}

function latLonToVec3(lat: number, lon: number, r: number): THREE.Vector3 {
  const phi = (90 - lat) * (Math.PI / 180);
  const theta = (lon + 180) * (Math.PI / 180);
  return new THREE.Vector3(
    -r * Math.sin(phi) * Math.cos(theta),
    r * Math.cos(phi),
    r * Math.sin(phi) * Math.sin(theta)
  );
}

function buildGraticule(radius: number): THREE.Group {
  const group = new THREE.Group();
  const mat = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.14 });

  for (let lat = -60; lat <= 60; lat += 30) {
    const pts: THREE.Vector3[] = [];
    for (let lon = -180; lon <= 180; lon += 6) {
      pts.push(latLonToVec3(lat, lon, radius));
    }
    group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
  }
  for (let lon = -180; lon < 180; lon += 30) {
    const pts: THREE.Vector3[] = [];
    for (let lat = -90; lat <= 90; lat += 6) {
      pts.push(latLonToVec3(lat, lon, radius));
    }
    group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
  }
  return group;
}

function buildLeoSatelliteMesh(): THREE.Group {
  const sat = new THREE.Group();
  const bus = new THREE.Mesh(
    new THREE.BoxGeometry(0.042, 0.032, 0.032),
    new THREE.MeshBasicMaterial({ color: 0xe2e8f0 })
  );
  sat.add(bus);

  const wingMat = new THREE.MeshBasicMaterial({
    color: 0xa855f7,
    transparent: true,
    opacity: 0.9,
  });
  const leftWing = new THREE.Mesh(new THREE.BoxGeometry(0.075, 0.006, 0.028), wingMat);
  leftWing.position.set(-0.068, 0, 0);
  const rightWing = new THREE.Mesh(new THREE.BoxGeometry(0.075, 0.006, 0.028), wingMat);
  rightWing.position.set(0.068, 0, 0);
  sat.add(leftWing);
  sat.add(rightWing);

  const halo = new THREE.Mesh(
    new THREE.SphereGeometry(0.05, 16, 16),
    new THREE.MeshBasicMaterial({ color: 0xc084fc, transparent: true, opacity: 0.28 })
  );
  sat.add(halo);
  return sat;
}

export function GlobeLab({
  nodes,
  assets,
  channels,
  activeSwapPath = [],
  eveMode,
  selectedAssetId,
  pulseKey,
  onSelectAsset,
  onRouteAsset,
}: GlobeLabProps) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [projected, setProjected] = useState<ProjectedHub[]>([]);
  const [wave, setWave] = useState<{ color: string; key: number } | null>(null);
  const [autoRotate, setAutoRotate] = useState(true);

  const nodesRef = useRef(nodes);
  const eveRef = useRef(eveMode);
  const autoRotateRef = useRef(autoRotate);
  const globeGroupRef = useRef<THREE.Group | null>(null);
  const arcsGroupRef = useRef<THREE.Group | null>(null);
  const hubMeshesRef = useRef<Map<string, THREE.Mesh>>(new Map());
  const photonRefs = useRef<
    Array<{ mesh: THREE.Mesh; curve: THREE.QuadraticBezierCurve3; speed: number; offset: number }>
  >([]);

  nodesRef.current = nodes;
  eveRef.current = eveMode;
  autoRotateRef.current = autoRotate;

  useEffect(() => {
    const container = wrapRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(
      46,
      Math.max(1, container.clientWidth) / Math.max(1, container.clientHeight),
      0.1,
      100
    );
    camera.position.set(0, 0.35, 3.25);

    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(container.clientWidth, container.clientHeight);

    const starBuf = new Float32Array(1800 * 3);
    for (let i = 0; i < 1800; i++) {
      starBuf[i * 3] = (Math.random() - 0.5) * 55;
      starBuf[i * 3 + 1] = (Math.random() - 0.5) * 55;
      starBuf[i * 3 + 2] = (Math.random() - 0.5) * 55;
    }
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute('position', new THREE.BufferAttribute(starBuf, 3));
    const stars = new THREE.Points(
      starGeo,
      new THREE.PointsMaterial({ color: 0xcbd5e1, size: 0.055, transparent: true, opacity: 0.55 })
    );
    scene.add(stars);

    const globeGroup = new THREE.Group();
    globeGroup.rotation.y = 0.85;
    globeGroup.rotation.x = 0.3;
    scene.add(globeGroup);
    globeGroupRef.current = globeGroup;

    const earth = new THREE.Mesh(
      new THREE.SphereGeometry(1, 64, 64),
      new THREE.MeshPhongMaterial({
        color: 0x07192f,
        emissive: 0x021226,
        emissiveIntensity: 0.85,
        specular: 0x38bdf8,
        shininess: 35,
        transparent: true,
        opacity: 0.9,
      })
    );
    globeGroup.add(earth);

    const graticule = buildGraticule(1.008);
    globeGroup.add(graticule);

    const atmosphere = new THREE.Mesh(
      new THREE.SphereGeometry(1.09, 48, 48),
      new THREE.ShaderMaterial({
        transparent: true,
        blending: THREE.AdditiveBlending,
        side: THREE.BackSide,
        uniforms: { glowColor: { value: new THREE.Color(0x38bdf8) } },
        vertexShader: `
          varying vec3 vNormal;
          void main() {
            vNormal = normalize(normalMatrix * normal);
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
        fragmentShader: `
          uniform vec3 glowColor;
          varying vec3 vNormal;
          void main() {
            float intensity = pow(0.62 - dot(vNormal, vec3(0.0, 0.0, 1.0)), 3.2);
            gl_FragColor = vec4(glowColor, intensity * 0.85);
          }
        `,
      })
    );
    scene.add(atmosphere);

    // Tilted LEO orbital plane + animated Micius-QEL-1 quantum satellite
    const orbitPivot1 = new THREE.Group();
    orbitPivot1.rotation.set(Math.PI / 2.35, 0.25, 0);
    globeGroup.add(orbitPivot1);

    const ringMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.22 });
    const ring1 = new THREE.Mesh(new THREE.TorusGeometry(1.32, 0.0035, 10, 128), ringMat);
    orbitPivot1.add(ring1);

    const leoSat1 = buildLeoSatelliteMesh();
    orbitPivot1.add(leoSat1);

    const orbitPivot2 = new THREE.Group();
    orbitPivot2.rotation.set(Math.PI / 2.1, -0.45, 0.2);
    globeGroup.add(orbitPivot2);

    const ring2 = new THREE.Mesh(
      new THREE.TorusGeometry(1.44, 0.0025, 10, 128),
      new THREE.MeshBasicMaterial({ color: 0xa855f7, transparent: true, opacity: 0.18 })
    );
    orbitPivot2.add(ring2);

    const leoSat2 = buildLeoSatelliteMesh();
    orbitPivot2.add(leoSat2);

    const arcsGroup = new THREE.Group();
    globeGroup.add(arcsGroup);
    arcsGroupRef.current = arcsGroup;

    scene.add(new THREE.AmbientLight(0x475569, 1.2));
    const sun = new THREE.DirectionalLight(0x7dd3fc, 1.6);
    sun.position.set(5, 4, 5);
    scene.add(sun);
    const rim = new THREE.PointLight(0x818cf8, 1.3, 25);
    rim.position.set(-4, -2, -3);
    scene.add(rim);

    const syncHubs = () => {
      const alive = new Set(nodesRef.current.map((n) => n.id));
      for (const [id, mesh] of hubMeshesRef.current.entries()) {
        if (!alive.has(id)) {
          globeGroup.remove(mesh);
          hubMeshesRef.current.delete(id);
        }
      }
      for (const n of nodesRef.current) {
        if (!hubMeshesRef.current.has(n.id)) {
          const pos = latLonToVec3(n.lat, n.lon, 1.025);
          const beacon = new THREE.Mesh(
            new THREE.SphereGeometry(0.026, 16, 16),
            new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
          );
          beacon.position.copy(pos);
          const halo = new THREE.Mesh(
            new THREE.SphereGeometry(0.056, 16, 16),
            new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.25 })
          );
          beacon.add(halo);
          globeGroup.add(beacon);
          hubMeshesRef.current.set(n.id, beacon);
        }
      }
    };
    syncHubs();

    let dragging = false;
    let lx = 0;
    let ly = 0;

    const down = (e: PointerEvent) => {
      dragging = true;
      setAutoRotate(false);
      lx = e.clientX;
      ly = e.clientY;
    };
    const move = (e: PointerEvent) => {
      if (!dragging) return;
      globeGroup.rotation.y += (e.clientX - lx) * 0.006;
      globeGroup.rotation.x = Math.max(-0.85, Math.min(0.85, globeGroup.rotation.x + (e.clientY - ly) * 0.005));
      lx = e.clientX;
      ly = e.clientY;
    };
    const up = () => {
      dragging = false;
    };

    canvas.addEventListener('pointerdown', down);
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);

    const resize = () => {
      const w = Math.max(1, container.clientWidth);
      const h = Math.max(1, container.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(container);

    const worldPos = new THREE.Vector3();
    const center = new THREE.Vector3();
    const camVec = new THREE.Vector3();
    let raf = 0;
    let lastProj = 0;

    const tick = (t: number) => {
      raf = requestAnimationFrame(tick);
      syncHubs();
      if (autoRotateRef.current && !dragging) globeGroup.rotation.y += 0.0011;
      stars.rotation.y += 0.00014;

      // Orbit Micius-class LEO quantum satellites along their orbital planes
      const ang1 = t * 0.00065;
      leoSat1.position.set(Math.cos(ang1) * 1.32, Math.sin(ang1) * 1.32, 0);
      leoSat1.rotation.z = ang1 + Math.PI / 2;

      const ang2 = -t * 0.00048 + 1.8;
      leoSat2.position.set(Math.cos(ang2) * 1.44, Math.sin(ang2) * 1.44, 0);
      leoSat2.rotation.z = ang2 + Math.PI / 2;

      const atmoMat = atmosphere.material as THREE.ShaderMaterial;
      atmoMat.uniforms.glowColor.value.setHex(eveRef.current ? 0xf43f5e : 0x38bdf8);

      const pulse = 1 + Math.sin(t * 0.004) * 0.28;
      hubMeshesRef.current.forEach((m) => {
        const halo = m.children[0] as THREE.Mesh | undefined;
        if (halo) {
          halo.scale.set(pulse, pulse, pulse);
          (halo.material as THREE.MeshBasicMaterial).color.setHex(eveRef.current ? 0xf43f5e : 0x38bdf8);
        }
      });

      for (const p of photonRefs.current) {
        const u = (t * p.speed + p.offset) % 1;
        p.curve.getPoint(u, p.mesh.position);
      }

      renderer.render(scene, camera);

      if (t - lastProj > 16) {
        lastProj = t;
        const w = container.clientWidth;
        const h = container.clientHeight;
        globeGroup.getWorldPosition(center);
        camVec.copy(camera.position).sub(center).normalize();
        const next: ProjectedHub[] = [];
        for (const n of nodesRef.current) {
          const m = hubMeshesRef.current.get(n.id);
          if (!m) continue;
          m.getWorldPosition(worldPos);
          const normal = worldPos.clone().sub(center).normalize();
          const front = normal.dot(camVec) > -0.1;
          const ndc = worldPos.clone().project(camera);
          next.push({
            id: n.id,
            x: (ndc.x * 0.5 + 0.5) * w,
            y: (-ndc.y * 0.5 + 0.5) * h,
            front,
          });
        }
        setProjected(next);
      }
    };

    raf = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      canvas.removeEventListener('pointerdown', down);
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      renderer.dispose();
    };
  }, []);

  // Build great-circle fiber, BSM repeater swap, and high-altitude LEO satellite FSO arcs
  useEffect(() => {
    const group = arcsGroupRef.current;
    if (!group) return;

    while (group.children.length > 0) {
      const child = group.children[0] as THREE.Line | THREE.Mesh;
      child.geometry?.dispose();
      const mat = child.material;
      if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
      else mat?.dispose();
      group.remove(child);
    }
    photonRefs.current = [];

    const byId = new Map(nodes.map((n) => [n.id, n]));

    // Draw active repeater or LEO satellite CHSH route highlight
    const realSwapNodes = activeSwapPath.filter((id) => byId.has(id));
    const isLeoSwap = activeSwapPath.some((id) => id.startsWith('leo-sat'));
    if (realSwapNodes.length >= 2) {
      for (let i = 0; i < realSwapNodes.length - 1; i++) {
        const s = byId.get(realSwapNodes[i]);
        const r = byId.get(realSwapNodes[i + 1]);
        if (!s || !r) continue;
        const start = latLonToVec3(s.lat, s.lon, 1.03);
        const end = latLonToVec3(r.lat, r.lon, 1.03);
        const apexRadius = isLeoSwap ? 1.56 : 1.36;
        const mid = start.clone().add(end).multiplyScalar(0.5);
        if (mid.lengthSq() < 1e-4) mid.set(0, 1, 0);
        mid.normalize().multiplyScalar(apexRadius);
        const curve = new THREE.QuadraticBezierCurve3(start, mid, end);
        const swapLine = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints(curve.getPoints(56)),
          new THREE.LineBasicMaterial({
            color: isLeoSwap ? 0xc084fc : 0x22d3ee,
            transparent: true,
            opacity: 0.92,
          })
        );
        group.add(swapLine);
      }
    }

    channels.slice(0, 14).forEach((ch, idx) => {
      const s = byId.get(ch.sender_id);
      const r = byId.get(ch.recipient_id);
      if (!s || !r) return;

      const isLeo = ch.transport_mode === 'leo_satellite';
      const start = latLonToVec3(s.lat, s.lon, 1.025);
      const end = latLonToVec3(r.lat, r.lon, 1.025);
      const mid = start.clone().add(end).multiplyScalar(0.5);
      if (mid.lengthSq() < 1e-4) mid.set(0, 1, 0);
      mid.normalize().multiplyScalar(isLeo ? 1.52 + (idx % 2) * 0.06 : 1.26 + (idx % 3) * 0.08);

      const curve = new THREE.QuadraticBezierCurve3(start, mid, end);
      const geo = new THREE.BufferGeometry().setFromPoints(curve.getPoints(52));
      const color =
        ch.state === 'superposed'
          ? isLeo
            ? 0xc084fc
            : 0xf59e0b
          : ch.state === 'confirmed'
            ? 0x10b981
            : 0xf43f5e;
      const line = new THREE.Line(
        geo,
        new THREE.LineBasicMaterial({
          color,
          transparent: true,
          opacity: ch.state === 'superposed' ? 0.95 : 0.44,
        })
      );
      group.add(line);

      if (ch.state === 'superposed') {
        const photon = new THREE.Mesh(
          new THREE.SphereGeometry(0.019, 12, 12),
          new THREE.MeshBasicMaterial({ color: isLeo ? 0xe9d5ff : 0xfde68a })
        );
        group.add(photon);
        photonRefs.current.push({
          mesh: photon,
          curve,
          speed: 0.00048 + (idx % 3) * 0.00012,
          offset: (idx * 0.37) % 1,
        });
      }
    });
  }, [channels, nodes, activeSwapPath]);

  useEffect(() => {
    if (!pulseKey) return;
    const color =
      pulseKey.tone === 'eve'
        ? '#f43f5e'
        : pulseKey.tone === 'ok'
          ? '#10b981'
          : pulseKey.tone === 'warn'
            ? '#f59e0b'
            : '#38bdf8';
    setWave({ color, key: pulseKey.id });
    const t = window.setTimeout(() => setWave(null), 900);
    return () => window.clearTimeout(t);
  }, [pulseKey?.id]);

  const assetsByNode = new Map<string, QuantumAsset[]>();
  for (const a of assets) {
    const arr = assetsByNode.get(a.owner_node_id) ?? [];
    arr.push(a);
    assetsByNode.set(a.owner_node_id, arr);
  }
  const activeAsset = assets.find((a) => a.id === selectedAssetId) ?? null;
  const leoChannelsCount = channels.filter((c) => c.transport_mode === 'leo_satellite').length;

  const resetCamera = () => {
    if (globeGroupRef.current) {
      globeGroupRef.current.rotation.y = 0.85;
      globeGroupRef.current.rotation.x = 0.3;
    }
    setAutoRotate(true);
  };

  return (
    <div ref={wrapRef} className="relative flex-1 min-h-[380px] overflow-hidden lab-bg select-none">
      <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
        <div className="w-[74vmin] max-w-[520px] aspect-square rounded-full border border-slate-500/[0.08]" />
      </div>

      <span className="pointer-events-none absolute top-3 left-3 w-3 h-3 border-t border-l border-cyan-400/35" />
      <span className="pointer-events-none absolute top-3 right-3 w-3 h-3 border-t border-r border-cyan-400/35" />

      <canvas ref={canvasRef} className="absolute inset-0 w-full h-full cursor-grab active:cursor-grabbing" />

      {wave && (
        <span
          key={wave.key}
          style={{ borderColor: wave.color }}
          className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-48 h-48 rounded-full border-2 animate-ping opacity-70"
        />
      )}

      {projected.map((p) => {
        const node = nodes.find((n) => n.id === p.id);
        if (!node) return null;
        const held = assetsByNode.get(node.id) ?? [];
        const canDrop = activeAsset !== null && activeAsset.owner_node_id !== node.id;

        return (
          <div
            key={node.id}
            style={{ left: `${p.x}px`, top: `${p.y}px`, opacity: p.front ? 1 : 0.22 }}
            className="absolute -translate-x-1/2 -translate-y-1/2 pointer-events-none transition-opacity duration-150"
          >
            <div className="pointer-events-auto flex flex-col items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  if (activeAsset && activeAsset.owner_node_id !== node.id) {
                    onRouteAsset(activeAsset.id, activeAsset.owner_node_id, node.id);
                  }
                }}
                className={`px-2.5 py-1 rounded-full text-[11px] font-mono border backdrop-blur-md shadow-xl transition-all whitespace-nowrap ${
                  canDrop
                    ? eveMode
                      ? 'bg-rose-950/90 border-rose-400 text-rose-100 ring-2 ring-rose-400/50 scale-105 cursor-pointer'
                      : 'bg-sky-950/90 border-sky-300 text-sky-50 ring-2 ring-sky-400/50 scale-105 cursor-pointer'
                    : 'bg-slate-950/80 border-sky-500/35 text-sky-100 cursor-default'
                }`}
              >
                <span className="font-semibold">{node.city}</span>
                <span className="text-slate-400 ml-1.5 text-[10px]">{node.operator}</span>
                {canDrop && (
                  <span className="ml-1.5 uppercase text-[9px] font-bold tracking-wider">
                    {eveMode ? 'Intercept' : 'Entangle →'}
                  </span>
                )}
              </button>

              {held.length > 0 && (
                <div className="flex items-center gap-1">
                  {held.map((asset) => {
                    const selected = asset.id === selectedAssetId;
                    const superposed = asset.status === 'superposed';
                    return (
                      <button
                        key={asset.id}
                        type="button"
                        onClick={() => onSelectAsset(selected ? null : asset.id)}
                        className={`flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono border backdrop-blur transition-all ${
                          selected
                            ? 'bg-amber-400 text-slate-950 border-amber-200 scale-105 shadow-lg shadow-amber-400/30'
                            : superposed
                              ? 'bg-amber-950/85 border-amber-400/70 text-amber-200 animate-pulse'
                              : 'bg-slate-950/85 border-slate-700 text-slate-200 hover:border-sky-400'
                        }`}
                      >
                        {asset.kind === 'key' ? (
                          <Key size={10} className={selected ? '' : 'text-amber-300'} />
                        ) : asset.kind === 'artifact' ? (
                          <Gem size={10} className={selected ? '' : 'text-indigo-300'} />
                        ) : (
                          <FileText size={10} className={selected ? '' : 'text-sky-300'} />
                        )}
                        {asset.name}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        );
      })}

      {/* Top-left telemetry & LEO constellation legend */}
      <div className="pointer-events-none absolute top-4 left-4 flex flex-col gap-2">
        <div className="glass-pill rounded-lg px-2.5 py-1.5 flex flex-wrap items-center gap-2.5 text-[10px] font-mono text-slate-300">
          <span>
            <strong className="text-slate-100">{nodes.length}</strong> hubs
          </span>
          <span className="h-3 w-px bg-slate-700/80" />
          <span className="flex items-center gap-1 text-purple-300">
            <Satellite size={11} /> 2 LEO FSO ({leoChannelsCount} beam{leoChannelsCount === 1 ? '' : 's'})
          </span>
          <span className="h-3 w-px bg-slate-700/80" />
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" /> Sup
          </span>
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> OK
          </span>
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-rose-400" /> Void
          </span>
        </div>
      </div>

      {/* Top-right viewport controls */}
      <div className="absolute top-4 right-4 flex items-center gap-1.5">
        {eveMode && (
          <div className="px-2.5 py-1.5 rounded-lg bg-rose-950/90 border border-rose-400/70 text-rose-100 text-[10px] font-mono uppercase tracking-wider flex items-center gap-1.5 shadow-lg shadow-rose-950/60">
            <ShieldAlert size={12} className="animate-pulse" /> Eve Active
          </div>
        )}
        <button
          type="button"
          onClick={() => setAutoRotate((v) => !v)}
          className="glass-pill p-1.5 rounded-lg text-slate-300 hover:text-cyan-200 hover:border-cyan-400/40 transition-colors"
          title={autoRotate ? 'Pause orbit' : 'Resume orbit'}
          aria-label={autoRotate ? 'Pause orbit' : 'Resume orbit'}
        >
          {autoRotate ? <Pause size={13} /> : <Play size={13} />}
        </button>
        <button
          type="button"
          onClick={resetCamera}
          className="glass-pill p-1.5 rounded-lg text-slate-300 hover:text-cyan-200 hover:border-cyan-400/40 transition-colors"
          title="Reset camera angle"
          aria-label="Reset camera angle"
        >
          <Compass size={13} />
        </button>
      </div>

      {/* Hub balance & escrow dock */}
      <div className="absolute bottom-3.5 left-3.5 right-3.5 flex flex-col gap-2 pointer-events-none">
        {activeAsset && (
          <div className="pointer-events-auto self-center px-3.5 py-1.5 rounded-full glass-panel border-amber-400/50 text-[11px] font-mono text-amber-200 flex items-center gap-2.5">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-ping" />
            <span>
              <strong>{activeAsset.name}</strong> selected — click any target hub to{' '}
              {eveMode ? 'simulate Eve interception' : 'entangle transfer'}
            </span>
            <button
              type="button"
              onClick={() => onSelectAsset(null)}
              className="text-slate-400 hover:text-white underline text-[10px]"
            >
              Esc
            </button>
          </div>
        )}
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-2 pointer-events-auto">
          {nodes.slice(0, 8).map((n) => {
            const heldCount = (assetsByNode.get(n.id) ?? []).length;
            return (
              <div
                key={n.id}
                className="glass-panel px-3 py-2 rounded-xl flex items-center justify-between gap-2 transition-colors hover:border-cyan-400/35"
              >
                <div className="min-w-0">
                  <div className="text-[11.5px] font-semibold text-slate-100 truncate flex items-center gap-1.5">
                    <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${eveMode ? 'bg-rose-400' : 'bg-cyan-400'}`} />
                    {n.city}
                  </div>
                  <div className="text-[9.5px] font-mono text-slate-400 truncate mt-0.5">
                    {n.role}
                    {heldCount > 0 && <span className="text-amber-300/90 ml-1">· {heldCount} asset</span>}
                  </div>
                </div>
                <div className="text-right font-mono tabular-nums shrink-0">
                  <div className="text-xs font-bold text-cyan-200">{n.balance.toFixed(0)}</div>
                  <div className="text-[8px] text-slate-500 uppercase tracking-wider">
                    {n.locked_balance > 0 ? (
                      <span className="text-amber-300/90">{n.locked_balance.toFixed(0)} lock</span>
                    ) : (
                      'CHY'
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

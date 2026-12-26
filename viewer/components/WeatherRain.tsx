"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";

export default function WeatherRain({ intensity }: { intensity: number }) {
  const geomRef = useRef<THREE.BufferGeometry>(null);
  const count = intensity >= 0.85 ? 900 : 480;

  const { positions, speeds } = useMemo(() => {
    const pos = new Float32Array(count * 6);
    const spd = new Float32Array(count);
    for (let i = 0; i < count; i += 1) {
      const x = (Math.random() - 0.5) * 46;
      const y = Math.random() * 34;
      const z = (Math.random() - 0.5) * 42;
      const len = 0.75 + Math.random() * 0.55;
      pos[i * 6] = x;
      pos[i * 6 + 1] = y;
      pos[i * 6 + 2] = z;
      pos[i * 6 + 3] = x - 0.12;
      pos[i * 6 + 4] = y - len;
      pos[i * 6 + 5] = z + 0.06;
      spd[i] = 22 + Math.random() * 14;
    }
    return { positions: pos, speeds: spd };
  }, [count]);

  useFrame((_, delta) => {
    const g = geomRef.current;
    if (!g || intensity <= 0) return;
    const attr = g.getAttribute("position") as THREE.BufferAttribute;
    const arr = attr.array as Float32Array;
    const dt = Math.min(delta, 0.05) * (0.7 + intensity * 0.65);

    for (let i = 0; i < count; i += 1) {
      const dy = speeds[i] * dt;
      arr[i * 6 + 1] -= dy;
      arr[i * 6 + 4] -= dy;
      if (arr[i * 6 + 1] < -0.5) {
        const ny = 30 + Math.random() * 6;
        const len = 0.85;
        arr[i * 6 + 1] = ny;
        arr[i * 6 + 4] = ny - len;
      }
    }
    attr.needsUpdate = true;
  });

  if (intensity <= 0) return null;

  return (
    <lineSegments>
      <bufferGeometry ref={geomRef}>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <lineBasicMaterial color="#cbd5e1" transparent opacity={0.42 * intensity} />
    </lineSegments>
  );
}

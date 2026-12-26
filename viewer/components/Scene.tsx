"use client";

import { ContactShadows, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { Suspense } from "react";
import GlbBuilding from "./GlbBuilding";
import ProceduralBuilding from "./ProceduralBuilding";
import type { ProjectUnit } from "@/lib/types";

type Props = {
  units: ProjectUnit[];
  modelUrl: string | null;
  selectedId: string | null;
  focusFloor: number | null;
  onSelect: (unit: ProjectUnit) => void;
  onSelectByObjectName: (objectName: string) => void;
};

export default function Scene({
  units,
  modelUrl,
  selectedId,
  focusFloor,
  onSelect,
  onSelectByObjectName,
}: Props) {
  const selectedUnit = units.find(
    (unit) => `${unit.building ?? "A"}-${unit.floor}-${unit.unit_no}` === selectedId,
  );

  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ position: [26, 16, 31], fov: 38, near: 0.1, far: 500 }}
      gl={{ antialias: true }}
      style={{ background: "transparent" }}
    >
      <color attach="background" args={["#0b1220"]} />
      <fog attach="fog" args={["#0b1220", 60, 160]} />

      <ambientLight intensity={0.55} />
      <hemisphereLight args={["#cfe0ff", "#101a2b", 0.7]} />
      <directionalLight
        position={[18, 26, 14]}
        intensity={2.1}
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-left={-30}
        shadow-camera-right={30}
        shadow-camera-top={30}
        shadow-camera-bottom={-30}
        shadow-bias={-0.0004}
      />
      <directionalLight position={[-16, 10, -12]} intensity={0.45} color="#9db4d6" />

      <Suspense fallback={null}>
        {modelUrl ? (
          <GlbBuilding
            url={modelUrl}
            units={units}
            selectedObjectName={selectedUnit?.object_name ?? null}
            onSelectByObjectName={onSelectByObjectName}
          />
        ) : (
          <ProceduralBuilding
            units={units}
            selectedId={selectedId}
            focusFloor={focusFloor}
            onSelect={onSelect}
          />
        )}
      </Suspense>

      {/* 地面 */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]} receiveShadow>
        <circleGeometry args={[46, 64]} />
        <meshStandardMaterial color="#111c2e" roughness={1} metalness={0} />
      </mesh>

      <ContactShadows
        position={[0, 0.01, 0]}
        opacity={0.45}
        scale={70}
        blur={2.4}
        far={30}
        resolution={1024}
        color="#000000"
      />

      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.08}
        minDistance={10}
        maxDistance={90}
        maxPolarAngle={Math.PI / 2.05}
        target={[0, 4.6, 0]}
      />
    </Canvas>
  );
}

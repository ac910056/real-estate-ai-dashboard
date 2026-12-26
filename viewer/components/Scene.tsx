"use client";

import { ContactShadows, OrbitControls } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useRef } from "react";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";
import ArchitecturalBuilding, { type BuildingViewMode } from "./ArchitecturalBuilding";
import GlbBuilding from "./GlbBuilding";
import WeatherRain from "./WeatherRain";
import type { SunState } from "@/lib/sun";
import type { ProjectUnit } from "@/lib/types";

type Props = {
  units: ProjectUnit[];
  maxFloor: number;
  modelUrl: string | null;
  selectedBuilding: string;
  activeFloor: number | null;
  selectedUnit: ProjectUnit | null;
  viewMode: BuildingViewMode;
  wireframe: boolean;
  sun: SunState;
  rainIntensity: number;
  hideLabels?: boolean;
  onSelectUnit: (unit: ProjectUnit) => void;
  onSelectByObjectName: (objectName: string) => void;
  onOpenFloor: (building: string, floor: number) => void;
};

/** 依目前賞屋視角模式平滑移動相機（全棟 / 鄰地 / 一樓大廳 / 整層打開俯視 / 單戶 3D 抽出特寫） */
function CameraRig({
  viewMode,
  maxFloor,
  activeFloor,
  buildingIndex,
  buildingCount,
}: {
  viewMode: BuildingViewMode;
  maxFloor: number;
  activeFloor: number | null;
  buildingIndex: number;
  buildingCount: number;
}) {
  const { camera } = useThree();
  const controlsRef = useRef<OrbitControlsImpl | null>(null);
  const desiredPos = useRef(new THREE.Vector3(0, 12, 32));
  const desiredTarget = useRef(new THREE.Vector3(0, 7, 0));
  const animating = useRef(false);

  useEffect(() => {
    const offsetX = (buildingIndex - (buildingCount - 1) / 2) * 6.6;
    const midY = Math.max(5.5, (maxFloor * 0.56) / 2 + 0.8);
    const floorY = activeFloor ? 1.04 + (activeFloor - 2) * 0.56 + 0.6 : midY;

    if (viewMode === "tower") {
      desiredPos.current.set(0, midY + 2.2, Math.max(26, maxFloor * 1.15));
      desiredTarget.current.set(0, midY, 0);
    } else if (viewMode === "surround") {
      desiredPos.current.set(22, midY + 14, 28);
      desiredTarget.current.set(0, midY * 0.7, 0);
    } else if (viewMode === "lobby") {
      desiredPos.current.set(0, 2.6, 13.5);
      desiredTarget.current.set(0, 1.0, 0);
    } else if (viewMode === "floor-open") {
      desiredPos.current.set(offsetX, floorY + 9.2, 6.8);
      desiredTarget.current.set(offsetX, floorY, 0);
    } else if (viewMode === "unit-pullout") {
      desiredPos.current.set(offsetX + 4.2, floorY + 7.2, 11.4);
      desiredTarget.current.set(offsetX, floorY + 1.4, 4.4);
    }
    animating.current = true;
  }, [viewMode, maxFloor, activeFloor, buildingIndex, buildingCount]);

  useFrame((_, delta) => {
    if (!animating.current) return;
    const t = Math.min(1, delta * 3.8);
    camera.position.lerp(desiredPos.current, t);
    if (controlsRef.current) {
      controlsRef.current.target.lerp(desiredTarget.current, t);
      controlsRef.current.update();
    }
    if (camera.position.distanceTo(desiredPos.current) < 0.08) {
      animating.current = false;
    }
  });

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      minDistance={5}
      maxDistance={85}
      maxPolarAngle={Math.PI / 2.02}
      onStart={() => {
        animating.current = false;
      }}
    />
  );
}

export default function Scene({
  units,
  maxFloor,
  modelUrl,
  selectedBuilding,
  activeFloor,
  selectedUnit,
  viewMode,
  wireframe,
  sun,
  rainIntensity,
  hideLabels = false,
  onSelectUnit,
  onSelectByObjectName,
  onOpenFloor,
}: Props) {
  const buildingNames = Array.from(
    new Set(units.map((u) => u.building?.trim() || "A")),
  ).sort((a, b) => a.localeCompare(b, "zh-Hant"));
  const targetB = selectedUnit?.building?.trim() || selectedBuilding || buildingNames[0] || "A";
  const bIdx = Math.max(0, buildingNames.indexOf(targetB));

  const bgColor = rainIntensity > 0 ? "#8a99ad" : sun.skyHorizonColor;

  return (
    <Canvas
      shadows
      dpr={[1, 1.5]}
      camera={{ position: [0, 10, 30], fov: 36, near: 0.1, far: 400 }}
      gl={{ antialias: true, powerPreference: "high-performance" }}
      style={{
        background: `linear-gradient(180deg, ${
          rainIntensity > 0 ? "#64748b" : sun.skyTopColor
        } 0%, ${bgColor} 78%, #d8dee6 100%)`,
      }}
    >
      <fog attach="fog" args={[bgColor, 55, 165]} />

      <ambientLight intensity={rainIntensity > 0 ? sun.ambientIntensity * 0.78 : sun.ambientIntensity} />
      <hemisphereLight args={[sun.skyTopColor, "#cbd5e1", sun.isNight ? 0.35 : 0.75]} />

      {/* 真實天文太陽主光源（即時投射動態陰影） */}
      <directionalLight
        position={sun.position}
        intensity={rainIntensity > 0 ? sun.lightIntensity * 0.55 : sun.lightIntensity}
        color={sun.lightColor}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-left={-34}
        shadow-camera-right={34}
        shadow-camera-top={34}
        shadow-camera-bottom={-34}
        shadow-camera-near={1}
        shadow-camera-far={130}
        shadow-bias={-0.0004}
      />
      <directionalLight position={[-18, 12, -16]} intensity={0.35} color="#dbeafe" />

      <Suspense fallback={null}>
        {modelUrl ? (
          <GlbBuilding
            url={modelUrl}
            units={units}
            selectedObjectName={selectedUnit?.object_name ?? null}
            onSelectByObjectName={onSelectByObjectName}
          />
        ) : (
          <ArchitecturalBuilding
            units={units}
            maxFloor={maxFloor}
            selectedBuilding={selectedBuilding}
            activeFloor={activeFloor}
            selectedUnit={selectedUnit}
            viewMode={viewMode}
            wireframe={wireframe}
            isNight={sun.isNight}
            hideLabels={hideLabels}
            onSelectUnit={onSelectUnit}
            onOpenFloor={onOpenFloor}
          />
        )}
      </Suspense>

      {/* 即時下雨 3D 雨絲 */}
      <WeatherRain intensity={rainIntensity} />

      {/* 城市地面 */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.13, 0]} receiveShadow>
        <circleGeometry args={[90, 64]} />
        <meshStandardMaterial color={sun.isNight ? "#1e293b" : "#e5e9ef"} roughness={0.98} />
      </mesh>

      <ContactShadows
        position={[0, -0.05, 0]}
        opacity={sun.isNight ? 0.2 : 0.32}
        scale={75}
        frames={1}
        blur={2.2}
        far={28}
        resolution={512}
        color="#334155"
      />

      <CameraRig
        viewMode={viewMode}
        maxFloor={maxFloor}
        activeFloor={activeFloor}
        buildingIndex={bIdx}
        buildingCount={Math.max(1, buildingNames.length)}
      />
    </Canvas>
  );
}

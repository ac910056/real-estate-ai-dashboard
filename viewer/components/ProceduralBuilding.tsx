"use client";

import { useMemo, useState } from "react";
import * as THREE from "three";
import type { ThreeEvent } from "@react-three/fiber";
import { STATUS_COLOR, unitId, type ProjectUnit } from "@/lib/types";

const FLOOR_HEIGHT = 0.66;
const BUILDING_SPACING = 8.0;
const WALL_DEPTH = 0.9;

type Props = {
  units: ProjectUnit[];
  selectedId: string | null;
  focusFloor: number | null;
  onSelect: (unit: ProjectUnit) => void;
};

type UnitBlock = {
  key: string;
  unit: ProjectUnit;
  position: [number, number, number];
  size: [number, number, number];
  rotationY: number;
};

type BuildingLayout = {
  building: string;
  offsetX: number;
  radius: number;
  floors: number[];
  blocks: UnitBlock[];
};

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function buildLayout(units: ProjectUnit[]): BuildingLayout[] {
  const byBuilding = new Map<string, ProjectUnit[]>();

  for (const unit of units) {
    const building = unit.building?.trim() || "A";
    const list = byBuilding.get(building) ?? [];
    list.push(unit);
    byBuilding.set(building, list);
  }

  const buildings = Array.from(byBuilding.keys()).sort((a, b) => a.localeCompare(b, "zh-Hant"));

  return buildings.map((building, index) => {
    const buildingUnits = byBuilding.get(building) ?? [];
    const floorNumbers = Array.from(
      new Set(buildingUnits.map((unit) => unit.floor).filter((floor) => floor > 0)),
    ).sort((a, b) => a - b);

    // 用平均坪數推算量體半徑，讓不同規模的建案比例看起來合理
    const areas = buildingUnits.map((unit) => unit.area_ping ?? 0).filter((area) => area > 0);
    const avgArea =
      areas.length > 0 ? areas.reduce((sum, area) => sum + area, 0) / areas.length : 32;
    const radius = clamp(1.5 + Math.sqrt(avgArea) * 0.22, 2.0, 3.4);

    const blocks: UnitBlock[] = [];

    for (const floor of floorNumbers) {
      const floorUnits = buildingUnits
        .filter((unit) => unit.floor === floor)
        .sort((a, b) => a.unit_no.localeCompare(b.unit_no, "zh-Hant", { numeric: true }));

      const count = Math.max(floorUnits.length, 1);
      // 沿圓周切分，讓同一層的戶別形成連續外牆
      const tangentialWidth = ((Math.PI * 2 * radius) / count) * 0.9;

      floorUnits.forEach((unit, unitIndex) => {
        const angle = (Math.PI * 2 * unitIndex) / count - Math.PI / 2;

        blocks.push({
          key: unitId(unit),
          unit,
          position: [
            Math.cos(angle) * radius,
            (floor - 0.5) * FLOOR_HEIGHT,
            Math.sin(angle) * radius,
          ],
          size: [tangentialWidth, FLOOR_HEIGHT * 0.8, WALL_DEPTH],
          // 讓方塊的外法線朝圓心外側
          rotationY: Math.PI / 2 - angle,
        });
      });
    }

    return {
      building,
      offsetX: (index - (buildings.length - 1) / 2) * BUILDING_SPACING,
      radius,
      floors: floorNumbers,
      blocks,
    };
  });
}

export default function ProceduralBuilding({ units, selectedId, focusFloor, onSelect }: Props) {
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);
  const layouts = useMemo(() => buildLayout(units), [units]);

  const handleClick = (event: ThreeEvent<MouseEvent>, unit: ProjectUnit) => {
    event.stopPropagation();
    onSelect(unit);
  };

  return (
    <group>
      {layouts.map((layout) => {
        const topFloor = layout.floors.length > 0 ? layout.floors[layout.floors.length - 1] : 1;

        return (
          <group key={layout.building} position={[layout.offsetX, 0, 0]}>
            {/* 建築外殼：讓戶別之間的縫隙呈現實體量體，而不是空洞 */}
            <mesh position={[0, (topFloor * FLOOR_HEIGHT) / 2, 0]} castShadow receiveShadow>
              <cylinderGeometry
                args={[layout.radius + 0.06, layout.radius + 0.06, topFloor * FLOOR_HEIGHT, 56]}
              />
              <meshStandardMaterial color="#2b3d55" roughness={0.95} metalness={0.04} />
            </mesh>

            {/* 每層樓板（略大於外牆，形成樓層線；頂層另做屋頂與女兒牆） */}
            {layout.floors
              .filter((floor) => floor !== topFloor)
              .map((floor) => (
                <mesh key={`slab-${floor}`} position={[0, floor * FLOOR_HEIGHT, 0]} receiveShadow>
                  <cylinderGeometry args={[layout.radius + 0.24, layout.radius + 0.24, 0.06, 56]} />
                  <meshStandardMaterial
                    color="#33465f"
                    roughness={0.95}
                    transparent
                    opacity={focusFloor === null || focusFloor === floor ? 1 : 0.28}
                  />
                </mesh>
              ))}

            {/* 屋頂版 */}
            <mesh position={[0, topFloor * FLOOR_HEIGHT + 0.05, 0]} castShadow receiveShadow>
              <cylinderGeometry args={[layout.radius + 0.24, layout.radius + 0.24, 0.1, 56]} />
              <meshStandardMaterial color="#3d526e" roughness={0.9} />
            </mesh>

            {/* 女兒牆 */}
            <mesh position={[0, topFloor * FLOOR_HEIGHT + 0.26, 0]} castShadow>
              <cylinderGeometry args={[layout.radius + 0.2, layout.radius + 0.2, 0.32, 56, 1, true]} />
              <meshStandardMaterial color="#42566f" roughness={0.9} side={THREE.DoubleSide} />
            </mesh>

            {/* 戶別量體：沿外環排列成連續立面 */}
            {layout.blocks.map((block) => {
              const isSelected = selectedId === block.key;
              const isHovered = hoveredKey === block.key;
              const dimmed = focusFloor !== null && focusFloor !== block.unit.floor;
              const baseColor = STATUS_COLOR[block.unit.status];

              return (
                <mesh
                  key={block.key}
                  position={block.position}
                  rotation={[0, block.rotationY, 0]}
                  scale={isSelected ? 1.08 : 1}
                  castShadow
                  receiveShadow
                  onClick={(event) => handleClick(event, block.unit)}
                  onPointerOver={(event) => {
                    event.stopPropagation();
                    setHoveredKey(block.key);
                    document.body.style.cursor = "pointer";
                  }}
                  onPointerOut={() => {
                    setHoveredKey(null);
                    document.body.style.cursor = "auto";
                  }}
                >
                  <boxGeometry args={block.size} />
                  <meshStandardMaterial
                    color={baseColor}
                    roughness={0.6}
                    metalness={0.12}
                    emissive={isSelected ? "#ffd166" : isHovered ? "#ffffff" : "#000000"}
                    emissiveIntensity={isSelected ? 0.6 : isHovered ? 0.2 : 0}
                    transparent
                    opacity={dimmed ? 0.14 : 1}
                  />
                </mesh>
              );
            })}

          </group>
        );
      })}
    </group>
  );
}

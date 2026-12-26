"use client";

import { Html } from "@react-three/drei";
import { useFrame, type ThreeEvent } from "@react-three/fiber";
import { useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { STATUS_COLOR, unitId, type ProjectUnit } from "@/lib/types";

export type BuildingViewMode = "tower" | "surround" | "lobby" | "floor-open" | "unit-pullout";

const FLOOR_H = 0.56;
const TOWER_W = 5.2;
const TOWER_D = 4.6;
const TOWER_GAP = 6.6;

type Props = {
  units: ProjectUnit[];
  maxFloor: number;
  selectedBuilding: string;
  activeFloor: number | null;
  selectedUnit: ProjectUnit | null;
  viewMode: BuildingViewMode;
  wireframe: boolean;
  isNight: boolean;
  hideLabels?: boolean;
  onSelectUnit: (unit: ProjectUnit) => void;
  onOpenFloor: (building: string, floor: number) => void;
};

/** 單戶 3D 精裝抽屜模型（含客廳、餐廳、廚房、主臥、書房、衛浴、陽台、更衣室） */
function PulledOutUnitInterior({
  unit,
  originPos,
  pullVec,
  wireframe,
}: {
  unit: ProjectUnit;
  originPos: [number, number, number];
  pullVec: [number, number, number];
  wireframe: boolean;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const progressRef = useRef(0);

  useFrame((_, delta) => {
    progressRef.current = Math.min(1, progressRef.current + delta * 2.8);
    const ease = 1 - Math.pow(1 - progressRef.current, 3);
    if (groupRef.current) {
      groupRef.current.position.set(
        originPos[0] + pullVec[0] * ease,
        originPos[1] + pullVec[1] * ease,
        originPos[2] + pullVec[2] * ease,
      );
      const s = 1 + 0.62 * ease;
      groupRef.current.scale.set(s, s, s);
    }
  });

  const isBig = (unit.area_ping ?? 32) >= 30;
  const W = isBig ? 4.4 : 3.6;
  const D = isBig ? 3.5 : 3.0;
  const wallH = 0.68;

  const rooms: Array<{ label: string; pos: [number, number, number] }> = isBig
    ? [
        { label: "玄關", pos: [-W * 0.36, wallH + 0.25, -D * 0.28] },
        { label: "客廳", pos: [-W * 0.14, wallH + 0.25, D * 0.16] },
        { label: "餐廳", pos: [-W * 0.08, wallH + 0.25, -D * 0.1] },
        { label: "廚房", pos: [W * 0.22, wallH + 0.25, -D * 0.24] },
        { label: "主臥", pos: [W * 0.24, wallH + 0.25, D * 0.22] },
        { label: "書房", pos: [W * 0.04, wallH + 0.25, D * 0.24] },
        { label: "衛浴", pos: [-W * 0.02, wallH + 0.25, -D * 0.32] },
        { label: "陽台", pos: [W * 0.42, wallH + 0.25, -D * 0.05] },
      ]
    : [
        { label: "客廳", pos: [-W * 0.22, wallH + 0.25, D * 0.16] },
        { label: "餐廚", pos: [-W * 0.16, wallH + 0.25, -D * 0.2] },
        { label: "主臥", pos: [W * 0.22, wallH + 0.25, D * 0.18] },
        { label: "次臥", pos: [W * 0.2, wallH + 0.25, -D * 0.18] },
        { label: "衛浴", pos: [0, wallH + 0.25, -D * 0.28] },
        { label: "陽台", pos: [-W * 0.42, wallH + 0.25, D * 0.16] },
      ];

  return (
    <group ref={groupRef} position={originPos}>
      {/* 底板＋柔和琥珀外框 */}
      <mesh position={[0, -0.05, 0]} castShadow receiveShadow>
        <boxGeometry args={[W + 0.22, 0.12, D + 0.22]} />
        <meshStandardMaterial color="#1e293b" roughness={0.6} wireframe={wireframe} />
      </mesh>
      {/* 溫潤橡木地板 */}
      <mesh position={[0, 0.02, 0]} receiveShadow>
        <boxGeometry args={[W, 0.04, D]} />
        <meshStandardMaterial color="#e8d4b4" roughness={0.75} wireframe={wireframe} />
      </mesh>
      {/* 衛浴與廚房磁磚區 */}
      <mesh position={[W * 0.12, 0.045, -D * 0.26]} receiveShadow>
        <boxGeometry args={[W * 0.48, 0.02, D * 0.36]} />
        <meshStandardMaterial color="#cbd5e1" roughness={0.45} />
      </mesh>
      {/* 陽台木紋地坪 */}
      <mesh position={[W * 0.44, 0.045, 0]} receiveShadow>
        <boxGeometry args={[0.45, 0.03, D * 0.72]} />
        <meshStandardMaterial color="#b48a64" roughness={0.85} />
      </mesh>

      {/* 四周外牆（低剖面牆讓室內一覽無遺） */}
      <mesh position={[0, wallH / 2, -D / 2]} castShadow>
        <boxGeometry args={[W, wallH, 0.08]} />
        <meshStandardMaterial color="#f8fafc" roughness={0.7} wireframe={wireframe} />
      </mesh>
      <mesh position={[0, wallH / 2, D / 2]} castShadow>
        <boxGeometry args={[W, wallH, 0.08]} />
        <meshStandardMaterial color="#e2e8f0" roughness={0.7} transparent opacity={0.45} />
      </mesh>
      <mesh position={[-W / 2, wallH / 2, 0]} castShadow>
        <boxGeometry args={[0.08, wallH, D]} />
        <meshStandardMaterial color="#f1f5f9" roughness={0.7} wireframe={wireframe} />
      </mesh>
      <mesh position={[W / 2, wallH / 2, 0]} castShadow>
        <boxGeometry args={[0.08, wallH, D]} />
        <meshStandardMaterial color="#94a3b8" roughness={0.3} transparent opacity={0.45} />
      </mesh>

      {/* 室內隔間牆 */}
      <mesh position={[W * 0.08, wallH * 0.45, D * 0.14]} castShadow>
        <boxGeometry args={[0.06, wallH * 0.9, D * 0.56]} />
        <meshStandardMaterial color="#f8fafc" roughness={0.8} />
      </mesh>
      <mesh position={[-W * 0.18, wallH * 0.45, -D * 0.12]} castShadow>
        <boxGeometry args={[W * 0.42, wallH * 0.9, 0.06]} />
        <meshStandardMaterial color="#f8fafc" roughness={0.8} />
      </mesh>
      <mesh position={[W * 0.14, wallH * 0.45, -D * 0.08]} castShadow>
        <boxGeometry args={[W * 0.48, wallH * 0.9, 0.06]} />
        <meshStandardMaterial color="#f8fafc" roughness={0.8} />
      </mesh>

      {/* 傢俱：客廳 L 型沙發 + 茶几 */}
      <mesh position={[-W * 0.24, 0.18, D * 0.22]} castShadow>
        <boxGeometry args={[0.88, 0.28, 0.36]} />
        <meshStandardMaterial color="#64748b" roughness={0.85} />
      </mesh>
      <mesh position={[-W * 0.22, 0.11, D * 0.02]} castShadow>
        <boxGeometry args={[0.48, 0.14, 0.28]} />
        <meshStandardMaterial color="#d4a644" roughness={0.4} metalness={0.2} />
      </mesh>

      {/* 傢俱：餐桌 */}
      <mesh position={[-W * 0.1, 0.16, -D * 0.04]} castShadow>
        <boxGeometry args={[0.62, 0.22, 0.34]} />
        <meshStandardMaterial color="#92400e" roughness={0.7} />
      </mesh>

      {/* 傢俱：廚房中島流理台 */}
      <mesh position={[W * 0.24, 0.2, -D * 0.34]} castShadow>
        <boxGeometry args={[0.95, 0.32, 0.28]} />
        <meshStandardMaterial color="#f1f5f9" roughness={0.35} />
      </mesh>

      {/* 傢俱：主臥雙人床 */}
      <mesh position={[W * 0.28, 0.16, D * 0.22]} castShadow>
        <boxGeometry args={[0.78, 0.24, 0.92]} />
        <meshStandardMaterial color="#ffffff" roughness={0.85} />
      </mesh>
      <mesh position={[W * 0.28, 0.24, D * 0.34]} castShadow>
        <boxGeometry args={[0.74, 0.1, 0.36]} />
        <meshStandardMaterial color="#d6b98c" roughness={0.9} />
      </mesh>

      {/* 空間繁體中文標籤 */}
      {rooms.map((r) => (
        <Html key={r.label} position={r.pos} center distanceFactor={13} zIndexRange={[5, 0]}>
          <div className="room-tag">{r.label}</div>
        </Html>
      ))}
    </group>
  );
}

/** 單棟現代住宅塔樓 */
function SingleTower({
  building,
  offsetX,
  maxFloor,
  towerUnits,
  activeFloor,
  isTargetBuilding,
  viewMode,
  selectedUnit,
  wireframe,
  isNight,
  hideLabels,
  onSelectUnit,
  onOpenFloor,
}: {
  building: string;
  offsetX: number;
  maxFloor: number;
  towerUnits: ProjectUnit[];
  activeFloor: number | null;
  isTargetBuilding: boolean;
  viewMode: BuildingViewMode;
  selectedUnit: ProjectUnit | null;
  wireframe: boolean;
  isNight: boolean;
  hideLabels: boolean;
  onSelectUnit: (u: ProjectUnit) => void;
  onOpenFloor: (building: string, floor: number) => void;
}) {
  const [hoveredUnitKey, setHoveredUnitKey] = useState<string | null>(null);
  const cutFloor =
    (viewMode === "floor-open" || viewMode === "unit-pullout") && isTargetBuilding && activeFloor
      ? activeFloor
      : maxFloor;

  const visibleFloors = useMemo(() => {
    const arr: number[] = [];
    for (let f = 2; f <= cutFloor; f += 1) arr.push(f);
    return arr;
  }, [cutFloor]);

  const openFloorUnits = useMemo(() => {
    if (!activeFloor) return [];
    return towerUnits
      .filter((u) => u.floor === activeFloor)
      .sort((a, b) => a.unit_no.localeCompare(b.unit_no, "zh-Hant", { numeric: true }));
  }, [towerUnits, activeFloor]);

  // 整層 8 戶標準矩形 4x2 平面座標（中間為電梯核心）
  const slotPositions: Array<[number, number, number, number]> = [
    [-TOWER_W * 0.34, -TOWER_D * 0.31, TOWER_W * 0.28, TOWER_D * 0.34],
    [-TOWER_W * 0.08, -TOWER_D * 0.31, TOWER_W * 0.22, TOWER_D * 0.34],
    [TOWER_W * 0.14, -TOWER_D * 0.31, TOWER_W * 0.22, TOWER_D * 0.34],
    [TOWER_W * 0.36, -TOWER_D * 0.31, TOWER_W * 0.24, TOWER_D * 0.34],
    [-TOWER_W * 0.34, TOWER_D * 0.31, TOWER_W * 0.28, TOWER_D * 0.34],
    [-TOWER_W * 0.08, TOWER_D * 0.31, TOWER_W * 0.22, TOWER_D * 0.34],
    [TOWER_W * 0.14, TOWER_D * 0.31, TOWER_W * 0.22, TOWER_D * 0.34],
    [TOWER_W * 0.36, TOWER_D * 0.31, TOWER_W * 0.24, TOWER_D * 0.34],
  ];

  const totalH = (cutFloor - 1) * FLOOR_H + 1.1;
  const isOtherDimmed = (viewMode === "floor-open" || viewMode === "unit-pullout") && !isTargetBuilding;

  return (
    <group position={[offsetX, 0, 0]}>
      {/* 1F 挑高石材迎賓大廳基座 */}
      <mesh position={[0, 0.52, 0]} castShadow receiveShadow>
        <boxGeometry args={[TOWER_W + 0.36, 1.04, TOWER_D + 0.36]} />
        <meshStandardMaterial
          color={viewMode === "lobby" ? "#c29f6d" : "#786758"}
          roughness={0.72}
          wireframe={wireframe}
          transparent={isOtherDimmed}
          opacity={isOtherDimmed ? 0.28 : 1}
        />
      </mesh>
      {/* 1F 落地玻璃門廳 */}
      <mesh position={[0, 0.44, (TOWER_D + 0.38) / 2]}>
        <boxGeometry args={[TOWER_W * 0.72, 0.68, 0.05]} />
        <meshStandardMaterial
          color={isNight ? "#fef08a" : "#334155"}
          emissive={isNight ? "#f59e0b" : "#000000"}
          emissiveIntensity={isNight ? 0.7 : 0}
          roughness={0.18}
          metalness={0.45}
        />
      </mesh>

      {/* 棟別上方浮標 A / B / C */}
      {!hideLabels && (viewMode === "tower" || viewMode === "surround") ? (
        <Html position={[0, totalH + 1.15, 0]} center distanceFactor={28} zIndexRange={[5, 0]}>
          <div className="tower-letter">{building}</div>
        </Html>
      ) : null}

      {/* 立面整棟貫穿直向裝飾柱線（大幅減少 draw calls 提升流暢度） */}
      {[-1.7, 0, 1.7].map((px) => {
        const colH = Math.max(0.5, (cutFloor - 1) * FLOOR_H);
        return (
          <mesh key={`col-${px}`} position={[px, 1.04 + colH / 2, (TOWER_D + 0.1) / 2]}>
            <boxGeometry args={[0.18, colH, 0.08]} />
            <meshStandardMaterial
              color="#b8b4ac"
              roughness={0.7}
              transparent={isOtherDimmed}
              opacity={isOtherDimmed ? 0.2 : 1}
            />
          </mesh>
        );
      })}

      {/* 住宅標準層逐層建構（帶陽台格柵＋玻璃窗帶＋樓層線） */}
      {visibleFloors.map((floor) => {
        const y = 1.04 + (floor - 2) * FLOOR_H + FLOOR_H / 2;
        const isHighlighted = activeFloor === floor && (isTargetBuilding || viewMode === "tower");
        const isOpenCutTop =
          (viewMode === "floor-open" || viewMode === "unit-pullout") &&
          isTargetBuilding &&
          activeFloor === floor;

        return (
          <group key={`${building}-f-${floor}`} position={[0, y, 0]}>
            {/* 結構核與玻璃窗帶 */}
            <mesh
              castShadow
              receiveShadow
              onClick={(e: ThreeEvent<MouseEvent>) => {
                e.stopPropagation();
                onOpenFloor(building, floor);
              }}
            >
              <boxGeometry args={[TOWER_W - 0.14, FLOOR_H * 0.76, TOWER_D - 0.14]} />
              <meshStandardMaterial
                color={
                  isHighlighted
                    ? "#f59e0b"
                    : isNight && (floor * 3 + building.charCodeAt(0)) % 3 !== 0
                    ? "#fde68a"
                    : "#475569"
                }
                emissive={
                  isHighlighted
                    ? "#f59e0b"
                    : isNight && (floor * 3 + building.charCodeAt(0)) % 3 !== 0
                    ? "#f59e0b"
                    : "#000000"
                }
                emissiveIntensity={isHighlighted ? 0.55 : isNight ? 0.42 : 0}
                roughness={0.28}
                metalness={0.35}
                wireframe={wireframe}
                transparent={isOtherDimmed}
                opacity={isOtherDimmed ? 0.25 : 1}
              />
            </mesh>

            {/* 樓板＋陽台外框（暖白灰精品石材立面） */}
            <mesh position={[0, -FLOOR_H * 0.42, 0]} castShadow receiveShadow>
              <boxGeometry args={[TOWER_W + 0.14, 0.11, TOWER_D + 0.14]} />
              <meshStandardMaterial
                color={isHighlighted ? "#fbbf24" : "#d6d3cd"}
                roughness={0.78}
                wireframe={wireframe}
                transparent={isOtherDimmed}
                opacity={isOtherDimmed ? 0.25 : 1}
              />
            </mesh>

            {/* 若此層被「整層打開」，在最上端直接渲染當層 8 戶 3D 剖面平面！ */}
            {isOpenCutTop ? (
              <group position={[0, FLOOR_H * 0.42, 0]}>
                {/* 中央電梯與梯廳 */}
                <mesh position={[0, 0.16, 0]} receiveShadow>
                  <boxGeometry args={[1.35, 0.3, 1.2]} />
                  <meshStandardMaterial color="#cbd5e1" roughness={0.65} />
                </mesh>
                {!hideLabels ? (
                  <Html position={[0, 0.45, 0]} center distanceFactor={14} zIndexRange={[5, 0]}>
                    <div className="core-tag">{building}棟 {floor}F 梯廳</div>
                  </Html>
                ) : null}

                {openFloorUnits.slice(0, 8).map((u, idx) => {
                  const slot = slotPositions[idx % slotPositions.length];
                  const uKey = unitId(u);
                  const isSel = selectedUnit && unitId(selectedUnit) === uKey;
                  const isHov = hoveredUnitKey === uKey;
                  const statusColor = STATUS_COLOR[u.status];

                  if (viewMode === "unit-pullout" && isSel) {
                    return (
                      <PulledOutUnitInterior
                        key={uKey}
                        unit={u}
                        originPos={[slot[0], 0.28, slot[1]]}
                        pullVec={[0, 1.4, 4.6]}
                        wireframe={wireframe}
                      />
                    );
                  }

                  return (
                    <group key={uKey} position={[slot[0], 0.18, slot[1]]}>
                      <mesh
                        castShadow
                        receiveShadow
                        onClick={(e: ThreeEvent<MouseEvent>) => {
                          e.stopPropagation();
                          onSelectUnit(u);
                        }}
                        onPointerOver={(e) => {
                          e.stopPropagation();
                          setHoveredUnitKey(uKey);
                          document.body.style.cursor = "pointer";
                        }}
                        onPointerOut={() => {
                          setHoveredUnitKey(null);
                          document.body.style.cursor = "auto";
                        }}
                      >
                        <boxGeometry args={[slot[2], 0.32, slot[3]]} />
                        <meshStandardMaterial
                          color={isSel ? "#f59e0b" : isHov ? "#fde047" : "#f3e3c6"}
                          emissive={isSel ? "#d97706" : isHov ? "#f59e0b" : "#000000"}
                          emissiveIntensity={isSel ? 0.35 : isHov ? 0.2 : 0}
                          roughness={0.65}
                        />
                      </mesh>
                      {/* 狀態邊條 */}
                      <mesh position={[0, 0.17, 0]}>
                        <boxGeometry args={[slot[2] * 0.92, 0.03, slot[3] * 0.92]} />
                        <meshStandardMaterial color={statusColor} roughness={0.5} />
                      </mesh>
                      {!hideLabels && viewMode === "floor-open" ? (
                        <Html position={[0, 0.42, 0]} center distanceFactor={14} zIndexRange={[5, 0]}>
                          <button
                            type="button"
                            className={`floor-unit-pill ${isSel ? "active" : ""}`}
                            onClick={(ev) => {
                              ev.stopPropagation();
                              onSelectUnit(u);
                            }}
                          >
                            {u.unit_no}
                          </button>
                        </Html>
                      ) : null}
                    </group>
                  );
                })}
              </group>
            ) : null}
          </group>
        );
      })}

      {/* 頂樓屋突＋精品框景冠頂（非剖面切開狀態時顯示） */}
      {cutFloor === maxFloor ? (
        <group position={[0, 1.04 + (maxFloor - 1) * FLOOR_H, 0]}>
          <mesh position={[0, 0.12, 0]} castShadow receiveShadow>
            <boxGeometry args={[TOWER_W + 0.26, 0.24, TOWER_D + 0.26]} />
            <meshStandardMaterial color="#b8b4ac" roughness={0.75} wireframe={wireframe} />
          </mesh>
          <mesh position={[0, 0.65, 0]} castShadow>
            <boxGeometry args={[TOWER_W * 0.52, 0.85, TOWER_D * 0.48]} />
            <meshStandardMaterial color="#64748b" roughness={0.6} wireframe={wireframe} />
          </mesh>
          {/* 屋頂綠化草皮 */}
          <mesh position={[0, 0.25, 0]}>
            <boxGeometry args={[TOWER_W * 0.82, 0.04, TOWER_D * 0.82]} />
            <meshStandardMaterial color="#4d7c59" roughness={0.95} />
          </mesh>
        </group>
      ) : null}
    </group>
  );
}

export default function ArchitecturalBuilding({
  units,
  maxFloor,
  selectedBuilding,
  activeFloor,
  selectedUnit,
  viewMode,
  wireframe,
  isNight,
  hideLabels = false,
  onSelectUnit,
  onOpenFloor,
}: Props) {
  const buildings = useMemo(() => {
    const s = new Set<string>();
    for (const u of units) s.add(u.building?.trim() || "A");
    const arr = Array.from(s).sort((a, b) => a.localeCompare(b, "zh-Hant"));
    return arr.length > 0 ? arr : ["A", "B", "C"];
  }, [units]);

  const byBuilding = useMemo(() => {
    const m = new Map<string, ProjectUnit[]>();
    for (const b of buildings) m.set(b, []);
    for (const u of units) {
      const k = u.building?.trim() || "A";
      m.get(k)?.push(u);
    }
    return m;
  }, [units, buildings]);

  const targetBuilding = selectedUnit?.building?.trim() || selectedBuilding || buildings[0];

  // 周邊鄰地灰模建築（讓建築像影片一樣坐落在真實都市街廓中，可清楚看到鄰棟陰影）
  const surroundBlocks: Array<{ pos: [number, number, number]; size: [number, number, number] }> = [
    { pos: [-16, 3.2, -9], size: [6.2, 6.4, 5.2] },
    { pos: [17, 4.4, -8], size: [5.8, 8.8, 5.5] },
    { pos: [-15, 2.5, 11], size: [5.4, 5.0, 4.6] },
    { pos: [16, 3.6, 12], size: [6.5, 7.2, 5.0] },
    { pos: [0, 3.0, -15], size: [11, 6.0, 4.8] },
    { pos: [-9, 2.1, -15], size: [5.5, 4.2, 4.4] },
    { pos: [10, 2.8, -14], size: [5.2, 5.6, 4.6] },
  ];

  // 基地前廣場景觀樹
  const trees: Array<[number, number]> = [
    [-10.5, 5.2],
    [-6.2, 5.6],
    [-1.8, 5.8],
    [2.2, 5.8],
    [6.6, 5.6],
    [10.6, 5.2],
  ];

  return (
    <group>
      {/* 基地石材地坪＋人行道 */}
      <mesh position={[0, -0.06, 0]} receiveShadow>
        <boxGeometry args={[buildings.length * TOWER_GAP + 6, 0.12, 12.5]} />
        <meshStandardMaterial color="#d8dce2" roughness={0.9} />
      </mesh>
      {/* 基地前方馬路 */}
      <mesh position={[0, -0.09, 8.2]} receiveShadow>
        <boxGeometry args={[48, 0.06, 4.4]} />
        <meshStandardMaterial color="#94a3b8" roughness={0.95} />
      </mesh>

      {/* 景觀行道樹 */}
      {trees.map(([tx, tz], i) => (
        <group key={`tree-${i}`} position={[tx, 0, tz]}>
          <mesh position={[0, 0.36, 0]} castShadow>
            <cylinderGeometry args={[0.07, 0.1, 0.72, 8]} />
            <meshStandardMaterial color="#6b4f3a" roughness={0.95} />
          </mesh>
          <mesh position={[0, 0.92, 0]} castShadow>
            <sphereGeometry args={[0.52, 12, 10]} />
            <meshStandardMaterial color="#4b7f52" roughness={0.9} />
          </mesh>
        </group>
      ))}

      {/* 四面鄰地灰模建築 */}
      {surroundBlocks.map((b, i) => (
        <mesh key={`sur-${i}`} position={b.pos} castShadow receiveShadow>
          <boxGeometry args={b.size} />
          <meshStandardMaterial
            color="#cbd5e1"
            roughness={0.92}
            transparent
            opacity={viewMode === "surround" ? 0.92 : 0.48}
          />
        </mesh>
      ))}

      {/* 主角建案各棟大樓 */}
      {buildings.map((b, idx) => {
        const offsetX = (idx - (buildings.length - 1) / 2) * TOWER_GAP;
        return (
          <SingleTower
            key={b}
            building={b}
            offsetX={offsetX}
            maxFloor={maxFloor}
            towerUnits={byBuilding.get(b) ?? []}
            activeFloor={activeFloor}
            isTargetBuilding={b === targetBuilding}
            viewMode={viewMode}
            selectedUnit={selectedUnit}
            wireframe={wireframe}
            isNight={isNight}
            hideLabels={hideLabels}
            onSelectUnit={onSelectUnit}
            onOpenFloor={onOpenFloor}
          />
        );
      })}
    </group>
  );
}

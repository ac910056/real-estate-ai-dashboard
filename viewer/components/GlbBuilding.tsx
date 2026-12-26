"use client";

import { useGLTF } from "@react-three/drei";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import type { ThreeEvent } from "@react-three/fiber";
import type { ProjectUnit } from "@/lib/types";

type Props = {
  url: string;
  units: ProjectUnit[];
  selectedObjectName: string | null;
  onSelectByObjectName: (objectName: string) => void;
};

/**
 * 載入 .glb / .gltf 建築模型。
 * 模型會自動縮放並貼齊地面，因此不要求建模時使用固定單位。
 * 戶別高亮依賴模型內的物件名稱與 project_units_3d.object_name 一致。
 */
export default function GlbBuilding({
  url,
  units,
  selectedObjectName,
  onSelectByObjectName,
}: Props) {
  const { scene } = useGLTF(url);
  const model = useMemo(() => scene.clone(true), [scene]);

  const transform = useMemo(() => {
    const box = new THREE.Box3().setFromObject(model);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const targetHeight = 13;
    const scale = size.y > 0 ? targetHeight / size.y : 1;

    return {
      scale,
      position: [-center.x * scale, -box.min.y * scale, -center.z * scale] as [
        number,
        number,
        number,
      ],
    };
  }, [model]);

  const objectNameToUnit = useMemo(() => {
    const map = new Map<string, ProjectUnit>();
    for (const unit of units) {
      if (unit.object_name) map.set(unit.object_name, unit);
    }
    return map;
  }, [units]);

  useEffect(() => {
    model.traverse((object) => {
      const mesh = object as THREE.Mesh;
      if (!mesh.isMesh) return;

      mesh.castShadow = true;
      mesh.receiveShadow = true;

      const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];

      for (const material of materials) {
        const standard = material as THREE.MeshStandardMaterial;
        if (!standard || !standard.emissive) continue;

        if (!standard.userData.originalEmissive) {
          standard.userData.originalEmissive = standard.emissive.clone();
          standard.userData.originalEmissiveIntensity = standard.emissiveIntensity ?? 0;
        }

        const isSelected = Boolean(selectedObjectName) && object.name === selectedObjectName;

        if (isSelected) {
          standard.emissive = new THREE.Color("#ffd166");
          standard.emissiveIntensity = 0.85;
        } else {
          standard.emissive = standard.userData.originalEmissive as THREE.Color;
          standard.emissiveIntensity = (standard.userData.originalEmissiveIntensity as number) ?? 0;
        }
        standard.needsUpdate = true;
      }
    });
  }, [model, selectedObjectName]);

  const handleClick = (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation();
    const name = event.object.name;
    if (name && objectNameToUnit.has(name)) {
      onSelectByObjectName(name);
    }
  };

  return (
    <group scale={transform.scale} position={transform.position}>
      <primitive object={model} onClick={handleClick} />
    </group>
  );
}

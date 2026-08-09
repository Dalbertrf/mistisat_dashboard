import { Canvas, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import type { TelemetrySample } from "../types/telemetry";

export interface AttitudeConvention {
  roll_sign: number;
  pitch_sign: number;
  yaw_sign: number;
  roll_offset_deg: number;
  pitch_offset_deg: number;
  yaw_offset_deg: number;
}

const defaultConvention: AttitudeConvention = {
  roll_sign: 1,
  pitch_sign: 1,
  yaw_sign: -1,
  roll_offset_deg: 0,
  pitch_offset_deg: 0,
  yaw_offset_deg: 0
};

type RotatingGroup = {
  rotation: {
    x: number;
    y: number;
    z: number;
  };
};

export function CubeSatModel({
  telemetry,
  convention = defaultConvention
}: {
  telemetry: TelemetrySample | null;
  convention?: AttitudeConvention;
}) {
  const target = useMemo(
    () => ({
      roll: toRad((telemetry?.roll_deg ?? 0) * convention.roll_sign + convention.roll_offset_deg),
      pitch: toRad((telemetry?.pitch_deg ?? 0) * convention.pitch_sign + convention.pitch_offset_deg),
      yaw: toRad((telemetry?.yaw_deg ?? 0) * convention.yaw_sign + convention.yaw_offset_deg)
    }),
    [telemetry?.roll_deg, telemetry?.pitch_deg, telemetry?.yaw_deg, convention]
  );
  return (
    <Canvas camera={{ position: [4.4, 3.0, 5.3], fov: 38 }} dpr={[1, 1.25]} performance={{ min: 0.5 }}>
      <ambientLight intensity={0.8} />
      <directionalLight position={[4, 5, 4]} intensity={1.5} />
      <SmoothedAttitude target={target} />
      <gridHelper args={[5, 8, "#1f5d9c", "#263241"]} />
    </Canvas>
  );
}

function SmoothedAttitude({ target }: { target: { roll: number; pitch: number; yaw: number } }) {
  const yawRef = useRef<RotatingGroup | null>(null);
  const pitchRef = useRef<RotatingGroup | null>(null);
  const rollRef = useRef<RotatingGroup | null>(null);

  useFrame((_, delta) => {
    const alpha = 1 - Math.exp(-10 * delta);
    if (yawRef.current) yawRef.current.rotation.y = lerpAngle(yawRef.current.rotation.y, target.yaw, alpha);
    if (pitchRef.current) pitchRef.current.rotation.z = lerpAngle(pitchRef.current.rotation.z, target.pitch, alpha);
    if (rollRef.current) rollRef.current.rotation.x = lerpAngle(rollRef.current.rotation.x, target.roll, alpha);
  });

  return (
    <group ref={yawRef} scale={0.78}>
      <group ref={pitchRef}>
        <group ref={rollRef}>
          <CubeSatBody />
        </group>
      </group>
    </group>
  );
}

function CubeSatBody() {
  return (
    <>
      <mesh>
        <boxGeometry args={[1.6, 1.1, 1.6]} />
        <meshStandardMaterial color="#111924" metalness={0.6} roughness={0.35} />
      </mesh>
      <mesh position={[0.82, 0, 0]}>
        <boxGeometry args={[0.06, 1.18, 1.68]} />
        <meshStandardMaterial color="#e53935" emissive="#501010" />
      </mesh>
      <mesh position={[0, 0.62, 0]}>
        <boxGeometry args={[1.45, 0.04, 1.45]} />
        <meshStandardMaterial color="#235dbe" metalness={0.2} roughness={0.2} />
      </mesh>
      <mesh position={[1.45, 0, 0]}>
        <coneGeometry args={[0.12, 0.55, 16]} />
        <meshStandardMaterial color="#ff3b30" emissive="#441010" />
      </mesh>
      {[
        [-1.35, 0, -1.35],
        [1.35, 0, -1.35],
        [1.35, 0, 1.35],
        [-1.35, 0, 1.35]
      ].map((pos, idx) => (
        <mesh key={idx} position={pos as [number, number, number]}>
          <cylinderGeometry args={[0.18, 0.18, 0.08, 16]} />
          <meshStandardMaterial color="#aeb7c2" />
        </mesh>
      ))}
    </>
  );
}

function toRad(degrees: number) {
  return (degrees * Math.PI) / 180;
}

function lerpAngle(current: number, target: number, alpha: number) {
  const delta = Math.atan2(Math.sin(target - current), Math.cos(target - current));
  return current + delta * alpha;
}

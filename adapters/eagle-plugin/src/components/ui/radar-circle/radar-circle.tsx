"use client";

import type { ComponentProps } from "react";

import { DotMatrix } from "../dot-matrix/dot-matrix";

type RadarCircleProps = Omit<ComponentProps<typeof DotMatrix>, "pattern" | "lattice">;

export function RadarCircle({ look, ...props }: RadarCircleProps) {
  return (
    <DotMatrix
      pattern="radar"
      lattice="circle"
      color="var(--chart-4)"
      look={{ dot: "round", ...look }}
      {...props}
    />
  );
}

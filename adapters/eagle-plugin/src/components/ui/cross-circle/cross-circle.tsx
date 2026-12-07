"use client";

import type { ComponentProps } from "react";

import { DotMatrix } from "../dot-matrix/dot-matrix";

type CrossCircleProps = Omit<ComponentProps<typeof DotMatrix>, "pattern" | "lattice">;

export function CrossCircle({ look, ...props }: CrossCircleProps) {
  return (
    <DotMatrix
      pattern="cross"
      lattice="circle"
      color="var(--chart-2)"
      look={{ dot: "diamond", ...look }}
      {...props}
    />
  );
}

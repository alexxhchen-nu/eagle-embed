"use client";

import type { ComponentProps } from "react";

import { DotMatrix } from "../dot-matrix/dot-matrix";

type CheckCircleProps = Omit<ComponentProps<typeof DotMatrix>, "pattern" | "lattice">;

export function CheckCircle({ look, ...props }: CheckCircleProps) {
  return (
    <DotMatrix
      pattern="check"
      lattice="circle"
      color="var(--chart-1)"
      look={{ dot: "round", ...look }}
      {...props}
    />
  );
}

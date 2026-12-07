"use client";

import type { ComponentProps } from "react";

import { DotMatrix } from "../dot-matrix/dot-matrix";

type SparkleCircleProps = Omit<ComponentProps<typeof DotMatrix>, "pattern" | "lattice">;

export function SparkleCircle({ look, ...props }: SparkleCircleProps) {
  return (
    <DotMatrix
      pattern="sparkle"
      lattice="circle"
      color="var(--chart-1)"
      look={{ dot: "square", ...look }}
      {...props}
    />
  );
}

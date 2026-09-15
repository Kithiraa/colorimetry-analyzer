export type BoundingBox = {
  id: string;
  x: number;
  y: number;
  width: number;
  height: number;
  source: "detected" | "manual";
};

export type Indicator = "ph" | "chlorine" | "hardness";

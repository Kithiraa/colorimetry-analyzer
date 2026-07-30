"use client";

import { useEffect, useRef, useState } from "react";
import { Stage, Layer, Group, Image as KonvaImage } from "react-konva";
import Konva from "konva";

type Props = {
  image: string | null;
};

export default function AnnotationCanvas({ image }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<Konva.Stage>(null);

  const [img, setImg] = useState<HTMLImageElement | null>(null);

  const [stageSize, setStageSize] = useState({
    width: 900,
    height: 700,
  });

  const [scale, setScale] = useState(1);

  const [position, setPosition] = useState({
    x: 0,
    y: 0,
  });

  const [minScale, setMinScale] = useState(1);

  // Load image
  useEffect(() => {
    if (!image) {
      setImg(null);
      return;
    }

    const imageObj = new window.Image();
    imageObj.src = image;

    imageObj.onload = () => {
      setImg(imageObj);

      if (!containerRef.current) return;

      const width = containerRef.current.clientWidth;
      const height = containerRef.current.clientHeight;

      const fitScale = Math.min(
        width / imageObj.width,
        height / imageObj.height
      );

      setMinScale(fitScale);
      setScale(fitScale);

      setPosition({
        x: (width - imageObj.width * fitScale) / 2,
        y: (height - imageObj.height * fitScale) / 2,
      });
    };
  }, [image]);

  // Resize canvas
  useEffect(() => {
    function updateSize() {
      if (!containerRef.current) return;

      setStageSize({
        width: containerRef.current.clientWidth,
        height: containerRef.current.clientHeight,
      });
    }

    updateSize();

    window.addEventListener("resize", updateSize);

    return () => window.removeEventListener("resize", updateSize);
  }, []);

  // Mouse wheel zoom
  const handleWheel = (e: Konva.KonvaEventObject<WheelEvent>) => {
    e.evt.preventDefault();

    const stage = stageRef.current;
    if (!stage) return;

    const oldScale = scale;

    const pointer = stage.getPointerPosition();
    if (!pointer) return;

    const scaleBy = 1.08;

    let newScale = e.evt.deltaY > 0 ? oldScale / scaleBy : oldScale * scaleBy;

    newScale = Math.max(minScale, Math.min(10, newScale));

    const mousePointTo = {
      x: (pointer.x - position.x) / oldScale,
      y: (pointer.y - position.y) / oldScale,
    };

    const newPos = {
      x: pointer.x - mousePointTo.x * newScale,
      y: pointer.y - mousePointTo.y * newScale,
    };

    setScale(newScale);
    setPosition(newPos);
  };

  if (!image) {
    return (
      <div className="flex h-[700px] items-center justify-center rounded-2xl border border-slate-700 bg-slate-900">
        <h2 className="text-gray-400">Upload an image to begin.</h2>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="h-[700px] w-full overflow-hidden rounded-2xl border border-slate-700 bg-slate-900"
    >
      <Stage
        ref={stageRef}
        width={stageSize.width}
        height={stageSize.height}
        onWheel={handleWheel}
        onDblClick={() => {
          setScale(minScale);

          if (img) {
            setPosition({
              x: (stageSize.width - img.width * minScale) / 2,
              y: (stageSize.height - img.height * minScale) / 2,
            });
          }
        }}
      >
        <Layer>
          <Group
            draggable
            x={position.x}
            y={position.y}
            scaleX={scale}
            scaleY={scale}
            onDragEnd={(e) => {
              setPosition({
                x: e.target.x(),
                y: e.target.y(),
              });
            }}
          >
            {img && <KonvaImage image={img} x={0} y={0} />}
          </Group>
        </Layer>
      </Stage>
    </div>
  );
}

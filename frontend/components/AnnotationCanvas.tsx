"use client";

import { useEffect, useRef, useState } from "react";
import { Stage, Layer, Group, Image as KonvaImage, Rect, Text, Transformer } from "react-konva";
import Konva from "konva";
import { BoundingBox, Indicator } from "@/types/annotation";
import { detectColourBoxes, Reading, sampleBox } from "@/lib/analysis";

type Props = { image: string | null; indicator: Indicator; sensitivity: number; accent: string };

export default function AnnotationCanvas({ image, indicator, sensitivity, accent }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<Konva.Stage>(null);
  const transformerRef = useRef<Konva.Transformer>(null);
  const rectRefs = useRef<Record<string, Konva.Rect | null>>({});
  const initialSensitivity = useRef(sensitivity);
  const initialIndicator = useRef(indicator);
  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const [size, setSize] = useState({ width: 800, height: 580 });
  const [scale, setScale] = useState(1);
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const [boxes, setBoxes] = useState<BoundingBox[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [drawMode, setDrawMode] = useState(false);
  const [start, setStart] = useState<{ x: number; y: number } | null>(null);
  const [draft, setDraft] = useState<BoundingBox | null>(null);
  const [readings, setReadings] = useState<Record<string, Reading>>({});
  const [readingsIndicator, setReadingsIndicator] = useState<Indicator | null>(null);
  const [scanSensitivity, setScanSensitivity] = useState(sensitivity);
  const [scanIndicator, setScanIndicator] = useState(indicator);
  const createdBoxIds = useRef<string[]>([]);

  useEffect(() => {
    if (!image) return;
    const loaded = new window.Image();
    loaded.onload = () => {
      setImg(loaded);
      const width = containerRef.current?.clientWidth || 800;
      const height = containerRef.current?.clientHeight || 580;
      const fit = Math.min(width / loaded.naturalWidth, height / loaded.naturalHeight);
      setScale(fit);
      setPosition({ x: (width - loaded.naturalWidth * fit) / 2, y: (height - loaded.naturalHeight * fit) / 2 });
      setBoxes(detectColourBoxes(loaded, initialSensitivity.current, initialIndicator.current));
      setSelected(null); setReadings({}); setDraft(null); createdBoxIds.current = [];
    };
    loaded.src = image;
  }, [image]); // Image changes remount this editor; sensitivity changes use the rescan effect below.

  useEffect(() => {
    if (!img || scanSensitivity === sensitivity && scanIndicator === indicator) return;
    const timer = window.setTimeout(() => {
      setBoxes(detectColourBoxes(img, sensitivity, indicator));
      setSelected(null); setReadings({}); setScanSensitivity(sensitivity); setScanIndicator(indicator); createdBoxIds.current = [];
    }, 250);
    return () => window.clearTimeout(timer);
  }, [img, scanSensitivity, sensitivity, scanIndicator, indicator]);

  useEffect(() => {
    if (!image) return;
    const observer = new ResizeObserver(() => {
      if (containerRef.current) setSize({ width: containerRef.current.clientWidth, height: containerRef.current.clientHeight });
    });
    if (containerRef.current) observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, [image]);

  useEffect(() => {
    const node = selected ? rectRefs.current[selected] : null;
    if (transformerRef.current) {
      transformerRef.current.nodes(node ? [node] : []);
      transformerRef.current.getLayer()?.batchDraw();
    }
  }, [selected, boxes]);

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, select, textarea, [contenteditable='true']")) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
        const id = createdBoxIds.current.pop();
        if (!id) return;
        event.preventDefault();
        setBoxes(previous => previous.filter(box => box.id !== id));
        setReadings(previous => { const next = { ...previous }; delete next[id]; return next; });
        if (selected === id) setSelected(null);
        return;
      }
      if (!selected || !["Delete", "Backspace"].includes(event.key)) return;
      event.preventDefault();
      setBoxes(previous => previous.filter(box => box.id !== selected));
      setSelected(null);
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [selected]);

  function point() {
    const pointer = stageRef.current?.getPointerPosition();
    if (!pointer || !img) return null;
    return { x: Math.max(0, Math.min(img.naturalWidth, (pointer.x - position.x) / scale)), y: Math.max(0, Math.min(img.naturalHeight, (pointer.y - position.y) / scale)) };
  }

  function updateBox(id: string, change: Partial<BoundingBox>) {
    setBoxes(previous => previous.map(box => box.id === id ? { ...box, ...change } : box));
    setReadings(previous => { const next = { ...previous }; delete next[id]; return next; });
  }

  function analyse() {
    if (!img) return;
    const next: Record<string, Reading> = {};
    for (const box of boxes) {
      const reading = sampleBox(img, box, indicator);
      if (reading) next[box.id] = reading;
    }
    setReadings(next);
    setReadingsIndicator(indicator);
  }

  function resetView() {
    if (!img) return;
    const fit = Math.min(size.width / img.naturalWidth, size.height / img.naturalHeight);
    setScale(fit);
    setPosition({ x: (size.width - img.naturalWidth * fit) / 2, y: (size.height - img.naturalHeight * fit) / 2 });
  }

  const fitScale = img ? Math.min(size.width / img.naturalWidth, size.height / img.naturalHeight) : 1;
  const zoomLevel = scale / fitScale;
  function zoomTo(level: number) {
    if (!img) return;
    const next = fitScale * Math.max(0.4, Math.min(5, level));
    const centre = { x: size.width / 2, y: size.height / 2 };
    setPosition({ x: centre.x - (centre.x - position.x) * next / scale, y: centre.y - (centre.y - position.y) * next / scale });
    setScale(next);
  }
  const selectedReading = selected && readingsIndicator === indicator ? readings[selected] : null;
  const scaleValues = indicator === "chlorine" ? [0, 10, 50, 100, 150, 200] : [0, 25, 50, 75, 125, 200, 250, 400, 500];
  const scalePosition = (value: number) => scaleValues.indexOf(value) / (scaleValues.length - 1) * 100;

  return (
    <section className="workspace-panel">
      <div className="panel-heading"><div><h2>Colour regions</h2></div><span className="count-pill">{boxes.length} boxes</span></div>
      <div className="toolbar">
        <button type="button" onClick={() => { if (img) { setBoxes(detectColourBoxes(img, sensitivity, indicator)); setReadings({}); setSelected(null); createdBoxIds.current = []; } }} disabled={!img}>Scan again</button>
        <button type="button" className={drawMode ? "active" : ""} onClick={() => setDrawMode(!drawMode)} disabled={!img}>{drawMode ? "Drawing: on" : "Draw box"}</button>
        <button type="button" onClick={() => { if (selected) { setBoxes(previous => previous.filter(box => box.id !== selected)); setSelected(null); } }} disabled={!selected}>Delete selected</button>
        <button type="button" onClick={() => { setBoxes([]); setSelected(null); setReadings({}); createdBoxIds.current = []; }} disabled={!boxes.length}>Delete all boxes</button>
        <button type="button" onClick={resetView} disabled={!img}>Reset view</button>
        <span className="zoom-controls"><button type="button" aria-label="Zoom out" onClick={() => zoomTo(zoomLevel / 1.25)} disabled={!img || zoomLevel <= 0.41}>−</button><input type="range" aria-label="Zoom level" min="0.4" max="5" step="0.05" value={Math.min(5, zoomLevel)} onChange={event => zoomTo(Number(event.target.value))} disabled={!img} /><button type="button" aria-label="Zoom in" onClick={() => zoomTo(zoomLevel * 1.25)} disabled={!img}>+</button><span>{Math.round(zoomLevel * 100)}%</span></span>
      </div>
      <p className="hint">Click a box to move or resize it, even while Draw box is on. Delete removes a selected box; Ctrl+Z undoes a box you drew. Scroll to zoom in or out.</p>
      <div ref={containerRef} className="canvas-shell">
        {!img && <div className="empty-canvas"><span>◇</span><strong>Image preview</strong><p>Drop an image in the upload panel to begin.</p></div>}
        {img && <Stage ref={stageRef} width={size.width} height={size.height}
          onWheel={event => {
            event.evt.preventDefault();
            const factor = Math.max(0.85, Math.min(1.15, Math.exp(-event.evt.deltaY * 0.002)));
            zoomTo(zoomLevel * factor);
          }}
          onMouseDown={event => {
            if (!drawMode || event.target !== stageRef.current && event.target.getClassName() !== "Image") return;
            const p = point(); if (p) { setStart(p); setDraft({ id: crypto.randomUUID(), ...p, width: 0, height: 0, source: "manual" }); }
          }}
          onMouseMove={() => {
            if (!start || !draft) return; const p = point(); if (!p) return;
            setDraft({ ...draft, x: Math.min(start.x, p.x), y: Math.min(start.y, p.y), width: Math.abs(p.x - start.x), height: Math.abs(p.y - start.y) });
          }}
          onMouseUp={() => { if (draft && draft.width > 5 && draft.height > 5) { setBoxes(previous => [...previous, draft]); createdBoxIds.current.push(draft.id); setSelected(draft.id); } setStart(null); setDraft(null); }}>
          <Layer><Group x={position.x} y={position.y} scaleX={scale} scaleY={scale} draggable={!drawMode}
            onDragEnd={event => { if (event.target === event.currentTarget) setPosition({ x: event.target.x(), y: event.target.y() }); }}>
            <KonvaImage image={img} />
            {boxes.map(box => <Rect key={box.id} ref={node => { rectRefs.current[box.id] = node; }}
              x={box.x} y={box.y} width={box.width} height={box.height} stroke={selected === box.id ? accent : "#53504a"}
              strokeWidth={2 / scale} fill={selected === box.id ? `${accent}22` : "#53504a11"} draggable
              onClick={() => setSelected(box.id)} onTap={() => setSelected(box.id)}
              onDragEnd={event => updateBox(box.id, { x: Math.max(0, Math.min(img.naturalWidth - box.width, event.target.x())), y: Math.max(0, Math.min(img.naturalHeight - box.height, event.target.y())) })}
              onTransformEnd={event => {
                const node = event.target as Konva.Rect;
                const width = Math.max(5, node.width() * node.scaleX()), height = Math.max(5, node.height() * node.scaleY());
                node.scale({ x: 1, y: 1 });
                updateBox(box.id, { x: Math.max(0, node.x()), y: Math.max(0, node.y()), width: Math.min(width, img.naturalWidth - node.x()), height: Math.min(height, img.naturalHeight - node.y()) });
              }} />)}
            {draft && <Rect x={draft.x} y={draft.y} width={draft.width} height={draft.height} stroke={accent} strokeWidth={2 / scale} dash={[6 / scale, 4 / scale]} listening={false} />}
            <Transformer ref={transformerRef} rotateEnabled={false} flipEnabled={false} keepRatio={false} enabledAnchors={["top-left", "top-center", "top-right", "middle-left", "middle-right", "bottom-left", "bottom-center", "bottom-right"]} borderStroke={accent} anchorFill={accent} anchorStroke="#fff" anchorSize={9} anchorStyleFunc={anchor => { anchor.cornerRadius(9); anchor.strokeWidth(1); }} boundBoxFunc={(oldBox, next) => next.width < 5 || next.height < 5 ? oldBox : next} />
          </Group></Layer>
          <Layer listening={false}>{boxes.map((box, index) => {
            const labelX = position.x + box.x * scale;
            const labelY = position.y + box.y * scale - 22;
            return <Group key={box.id} x={Math.max(0, Math.min(size.width - 30, labelX))} y={Math.max(0, labelY)}><Rect width={27} height={18} cornerRadius={3} fill={selected === box.id ? accent : "#53504a"} /><Text text={String(index + 1)} width={27} height={18} align="center" verticalAlign="middle" fill="white" fontSize={11} fontStyle="bold" /></Group>;
          })}</Layer>
        </Stage>}
      </div>
      <div className="results-heading"><div><h2>Readings</h2></div><button type="button" className="primary-button" disabled={!boxes.length} onClick={analyse}>Analyse boxes</button></div>
      <p className="hint">Demo colour reference match. The range shows the two closest references, not a statistical confidence interval.</p>
      <div className="results-grid">{boxes.map((box, index) => {
        const reading = readingsIndicator === indicator ? readings[box.id] : undefined;
        return <button type="button" key={box.id} className={`result-card ${selected === box.id ? "selected" : ""}`} onClick={() => setSelected(box.id)}>
          <span className="result-index">REGION {String(index + 1).padStart(2, "0")} · {box.source}</span>
          <span className="result-main"><span className="swatch" style={{ background: reading?.hex || "#334155" }} /> <strong>{reading ? `${reading.value} ${reading.unit}` : "Awaiting analysis"}</strong></span>
          <span className="result-meta">{reading ? `${reading.hex.toUpperCase()} · RGB ${reading.rgb.join(", ")}` : `${Math.round(box.width)} × ${Math.round(box.height)} px`}</span>
        </button>;
      })}</div>
      {selectedReading && <div className="reading-scale"><strong>Region {boxes.findIndex(box => box.id === selected) + 1}: {selectedReading.value} ppm</strong><p>Nearby reference range: {selectedReading.low}–{selectedReading.high} ppm</p><div className="scale-track"><span className="scale-range" style={{ left: `${scalePosition(selectedReading.low)}%`, width: `${scalePosition(selectedReading.high) - scalePosition(selectedReading.low)}%` }} /><span className="scale-marker" style={{ left: `${scalePosition(selectedReading.value)}%` }} /></div><div className="scale-labels">{scaleValues.map(value => <span key={value}>{value}</span>)}</div></div>}
      {img && boxes.length === 0 && <p className="no-regions">No clear colour squares found. Draw a box around the patch you want to analyse.</p>}
    </section>
  );
}

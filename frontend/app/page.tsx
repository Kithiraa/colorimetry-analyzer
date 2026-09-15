"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import AnnotationCanvas from "@/components/AnnotationCanvas";
import { Indicator } from "@/types/annotation";

export default function Home() {
  const [theme, setTheme] = useState<"cool" | "dark">("cool");
  const [image, setImage] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [indicator, setIndicator] = useState<Indicator>("hardness");
  const [sensitivity, setSensitivity] = useState(50);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const imageRef = useRef<string | null>(null);

  useEffect(() => () => { if (imageRef.current) URL.revokeObjectURL(imageRef.current); }, []);
  useEffect(() => {
    const frame = window.requestAnimationFrame(() => {
      try { if (window.localStorage.getItem("chromakey-theme-v3") === "dark") setTheme("dark"); } catch { /* Theme selection still works without storage. */ }
    });
    return () => window.cancelAnimationFrame(frame);
  }, []);
  const loadImage = useCallback((file?: File) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) { setError("Choose a supported image file."); return; }
    if (imageRef.current) URL.revokeObjectURL(imageRef.current);
    const url = URL.createObjectURL(file);
    imageRef.current = url; setImage(url); setName(file.name); setError("");
  }, []);

  useEffect(() => {
    function paste(event: ClipboardEvent) {
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, [contenteditable='true']")) return;
      const file = [...(event.clipboardData?.items || [])].find(item => item.type.startsWith("image/"))?.getAsFile();
      if (file) { event.preventDefault(); loadImage(file); }
    }
    window.addEventListener("paste", paste);
    return () => window.removeEventListener("paste", paste);
  }, [loadImage]);

  return <main className="app-shell" data-theme={theme}>
    <div className="topbar"><div className="brand-name">Chroma Key</div><div className="topbar-controls"><span className="topbar-tag">Test strip image analyser</span><label htmlFor="theme-select">Theme</label><select id="theme-select" value={theme} onChange={event => { const choice = event.target.value as "cool" | "dark"; setTheme(choice); try { window.localStorage.setItem("chromakey-theme-v3", choice); } catch { /* Browser storage is optional. */ } }}><option value="cool">Cool Greige · green</option><option value="dark">Dark mode</option></select><span className="theme-chip" aria-live="polite"><span className="theme-dot" />{theme === "dark" ? "Dark mode" : "Cool / green"}</span></div></div>
    <div className="app-content">
      <header className="hero"><div><h1>Test strip analysis</h1><p>Upload an image, check the colour regions, then analyse them.</p></div></header>
      <div className="work-grid"><aside className="control-panel">
        <div className="panel-heading"><div><h2>Image</h2></div></div>
        <label className="field-label" htmlFor="indicator">Indicator type</label>
        <select id="indicator" value={indicator} onChange={event => setIndicator(event.target.value as Indicator)}>
          <option value="hardness">Water hardness</option><option value="chlorine">Chlorine</option>
        </select>
        <label className="field-label" htmlFor="sensitivity">Detection sensitivity: {sensitivity}%</label>
        <input id="sensitivity" type="range" min="0" max="100" value={sensitivity} onChange={event => setSensitivity(Number(event.target.value))} />
        <p className="field-help">Lower detects stronger colour only. Higher includes paler patches, but may pick up tape or background colours. Changing it rescans the image.</p>
        <label className="field-label upload-label" htmlFor="image-upload">Choose an image</label>
        <div className={`dropzone ${dragging ? "dragging" : ""}`} role="button" tabIndex={0}
          onClick={() => document.getElementById("image-upload")?.click()}
          onKeyDown={event => { if (event.key === "Enter" || event.key === " ") document.getElementById("image-upload")?.click(); }}
          onDragOver={event => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={event => { event.preventDefault(); setDragging(false); loadImage(event.dataTransfer.files[0]); }}>
          <span className="upload-icon">↑</span><strong>Drop, paste, or choose an image</strong><span>Ctrl+V works anywhere on this page</span><small>PNG · JPG · WEBP · browser-supported images</small>
        </div>
        <input id="image-upload" className="visually-hidden" type="file" accept="image/*" onChange={event => { loadImage(event.target.files?.[0]); event.target.value = ""; }} />
        {error && <p className="error-text">{error}</p>}
        <div className="file-status"><span className={`status-dot ${image ? "loaded" : ""}`} /><div><strong>{image ? "Image ready" : "Waiting for image"}</strong><span>{image ? name : "Your image stays in this browser session"}</span></div></div>
        <div className="guide"><strong>Sampling</strong><p>The analyser samples the centre of each box. For hardness it rejects yellow tape and paper; if there is too little pad colour, it leaves the reading blank. Keep the box on the coloured pad when possible.</p></div>
      </aside><AnnotationCanvas key={image || "empty"} image={image} indicator={indicator} sensitivity={sensitivity} accent={theme === "dark" ? "#8FBD97" : "#58705B"} /></div>
    </div>
  </main>;
}

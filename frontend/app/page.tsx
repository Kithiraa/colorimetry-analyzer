"use client";

import { useState } from "react";
import AnnotationCanvas from "@/components/AnnotationCanvas";

export default function Home() {
  const [image, setImage] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  function loadImage(file: File) {
    setImage(URL.createObjectURL(file));
  }

  function handleUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;

    loadImage(file);
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);

    const file = event.dataTransfer.files?.[0];
    if (!file) return;

    loadImage(file);
  }

  return (
    <main className="min-h-screen bg-[#0B1120] text-white">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col p-10">
        {/* Header */}
        <header className="mb-10">
          <h1 className="text-5xl font-bold tracking-tight">
            Colorimetry
            <span className="text-blue-500"> Analyzer</span>
          </h1>

          <p className="mt-3 max-w-xl text-gray-400">
            Upload an assay image to detect test regions, analyse colour values,
            and predict concentration using machine learning.
          </p>
        </header>

        <div className="grid flex-1 gap-8 lg:grid-cols-3">
          {/* Sidebar */}
          <div className="rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-xl">
            <h2 className="mb-6 text-xl font-semibold">Image Upload</h2>

            <div
              onClick={() => document.getElementById("image-upload")?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition-all duration-200 ${
                dragging
                  ? "border-blue-400 bg-blue-500/10"
                  : "border-blue-500/40 hover:border-blue-400 hover:bg-slate-800"
              }`}
            >
              <span className="mb-4 text-6xl">📷</span>

              <h3 className="text-lg font-semibold">Drag & Drop</h3>

              <p className="mt-2 text-sm text-gray-400">or click to browse</p>

              <p className="mt-4 text-xs text-gray-500">JPG • PNG • TIFF</p>

              <input
                id="image-upload"
                type="file"
                accept="image/*"
                onChange={handleUpload}
                className="hidden"
              />
            </div>

            <div className="mt-8 rounded-xl bg-slate-800 p-4">
              <p className="text-sm text-gray-400">Status</p>

              <p className="mt-1 font-medium text-green-400">
                {image ? "Image Loaded" : "Waiting for Image"}
              </p>
            </div>
          </div>

          {/* Image Viewer */}
          <div className="lg:col-span-2">
            <AnnotationCanvas image={image} />
          </div>
        </div>
      </div>
    </main>
  );
}

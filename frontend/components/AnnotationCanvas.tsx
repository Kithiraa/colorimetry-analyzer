"use client";

type Props = {
  image: string | null;
};

export default function AnnotationCanvas({ image }: Props) {
  if (!image) {
    return (
      <div className="flex h-full min-h-[650px] items-center justify-center rounded-2xl border border-slate-700 bg-slate-900">
        <div className="text-center">
          <div className="mb-5 text-8xl opacity-30">🧪</div>

          <h2 className="text-3xl font-semibold">
            No Image Uploaded
          </h2>

          <p className="mt-3 text-gray-500">
            Upload or drag an assay image.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-[650px] items-center justify-center rounded-2xl border border-slate-700 bg-slate-900">
      <img
        src={image}
        alt="Uploaded"
        className="max-h-[90%] max-w-[90%] object-contain"
      />
    </div>
  );
}
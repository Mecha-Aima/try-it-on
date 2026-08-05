import { useEffect, useRef, useState } from "react";
import { uploadWardrobeItem } from "../api/wardrobe";
import type { WardrobeItemOut } from "../types/api";

interface WardrobeUploaderProps {
  onUploaded: (item: WardrobeItemOut) => void;
}

type UploadStatus = "queued" | "uploading" | "ready" | "failed";

interface UploadQueueItem {
  id: string;
  file: File;
  previewUrl: string;
  progress: number;
  status: UploadStatus;
  error?: string;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function createQueueId(file: File): string {
  const uniqueId = "randomUUID" in crypto ? crypto.randomUUID() : Math.random().toString(36).slice(2);
  return `${file.name}-${file.lastModified}-${uniqueId}`;
}

export function WardrobeUploader({ onUploaded }: WardrobeUploaderProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const previewUrlsRef = useRef<string[]>([]);
  const [queue, setQueue] = useState<UploadQueueItem[]>([]);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const previewUrls = previewUrlsRef.current;

    return () => {
      previewUrls.forEach((previewUrl) => URL.revokeObjectURL(previewUrl));
    };
  }, []);

  const addFiles = (fileList: FileList | File[]) => {
    const imageFiles = Array.from(fileList).filter((file) => file.type.startsWith("image/"));
    const nextItems = imageFiles.map((file) => {
      const previewUrl = URL.createObjectURL(file);
      previewUrlsRef.current.push(previewUrl);

      return {
        id: createQueueId(file),
        file,
        previewUrl,
        progress: 0,
        status: "queued" as UploadStatus,
      };
    });

    setQueue((current) => [...nextItems, ...current]);
  };

  const patchQueueItem = (id: string, patch: Partial<UploadQueueItem>) => {
    setQueue((current) => current.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  };

  const uploadOne = async (item: UploadQueueItem) => {
    patchQueueItem(item.id, { status: "uploading", progress: 12, error: undefined });

    const timer = window.setInterval(() => {
      setQueue((current) =>
        current.map((queuedItem) =>
          queuedItem.id === item.id && queuedItem.progress < 86
            ? { ...queuedItem, progress: queuedItem.progress + 7 }
            : queuedItem,
        ),
      );
    }, 220);

    try {
      const uploaded = await uploadWardrobeItem(item.file);
      window.clearInterval(timer);
      patchQueueItem(item.id, { status: "ready", progress: 100 });
      onUploaded(uploaded);
    } catch (error) {
      window.clearInterval(timer);
      patchQueueItem(item.id, {
        status: "failed",
        progress: 100,
        error: error instanceof Error ? error.message : "Upload failed",
      });
    }
  };

  const uploadQueued = async () => {
    const pending = queue.filter((item) => item.status === "queued" || item.status === "failed");
    if (pending.length === 0) return;

    setBusy(true);
    for (const item of pending) {
      await uploadOne(item);
    }
    setBusy(false);
  };

  return (
    <section className="wardrobe-panel wardrobe-upload-panel" aria-labelledby="wardrobe-upload-title">
      <div className="wardrobe-section-header">
        <div>
          <p className="wardrobe-eyebrow">Upload</p>
          <h2 id="wardrobe-upload-title">Add Clothing Photos</h2>
        </div>
        <button
          className="wardrobe-primary-button"
          type="button"
          disabled={busy || queue.every((item) => item.status === "ready")}
          onClick={uploadQueued}
        >
          Upload selected
        </button>
      </div>

      <div className="wardrobe-upload-body">
        <div
          className="wardrobe-dropzone"
          data-dragging={dragging}
          onClick={() => inputRef.current?.click()}
          onDragEnter={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            addFiles(event.dataTransfer.files);
          }}
          role="button"
          tabIndex={0}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
          }}
        >
          <input
            ref={inputRef}
            type="file"
            accept="image/png,image/jpeg"
            multiple
            onChange={(event) => {
              if (event.target.files) addFiles(event.target.files);
              event.currentTarget.value = "";
            }}
          />
          <span className="wardrobe-dropzone-icon">+</span>
          <strong>Drop images here</strong>
          <small>JPG or PNG, one garment per photo</small>
        </div>

        <div className="wardrobe-upload-list" aria-live="polite">
          {queue.length === 0 ? (
            <article className="wardrobe-upload-row wardrobe-empty-preview">
              <div className="wardrobe-preview-box" />
              <div className="wardrobe-upload-meta">
                <strong>Preview: uploaded_item_draft.png</strong>
                <span>AI tags will appear after upload</span>
                <div className="wardrobe-progress"><span style={{ width: "0%" }} /></div>
              </div>
            </article>
          ) : (
            queue.map((item) => (
              <article className="wardrobe-upload-row" key={item.id}>
                <img src={item.previewUrl} alt="" />
                <div className="wardrobe-upload-meta">
                  <strong>{item.file.name}</strong>
                  <span>
                    {formatBytes(item.file.size)} · {item.status}
                  </span>
                  {item.error ? <em>{item.error}</em> : null}
                  <div className="wardrobe-progress" aria-label={`${item.file.name} upload progress`}>
                    <span style={{ width: `${item.progress}%` }} />
                  </div>
                </div>
              </article>
            ))
          )}
        </div>
      </div>
    </section>
  );
}

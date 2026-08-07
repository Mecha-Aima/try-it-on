import { type ChangeEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { listAvatars, uploadAvatar } from "../api/avatar";
import { createSavedLook } from "../api/saved";
import { deleteWardrobeItem, listWardrobeItems, updateWardrobeItem, wardrobeImageUrl } from "../api/wardrobe";
import { getVisualizeJob, submitVisualizeJob } from "../api/visualize";
import type { AvatarOut, GarmentCategory, JobStatus, OccasionTag, WardrobeItemOut } from "../types/api";
import "./Wardrobe.css";

const ALL_CATEGORIES: GarmentCategory[] = ["top", "bottom", "dress", "shoes", "accessory"];
const ALL_OCCASIONS: OccasionTag[] = ["work", "casual", "formal", "party", "sport"];
const POLL_INTERVAL_MS = 1500;

interface EditDraft {
  id: string;
  name: string;
  category: GarmentCategory | "";
  color: string;
  material: string;
  season: string;
  occasion_tags: OccasionTag[];
}

function createDraft(item: WardrobeItemOut): EditDraft {
  return {
    id: item.id,
    name: item.name ?? "",
    category: item.category ?? "",
    color: item.color ?? "",
    material: item.material ?? "",
    season: item.season ?? "",
    occasion_tags: [...item.occasion_tags],
  };
}

function formatCategory(category: GarmentCategory | null): string {
  if (!category) return "Uncategorized";
  return category.charAt(0).toUpperCase() + category.slice(1);
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}

export default function Visualize() {
  const location = useLocation();
  const navigate = useNavigate();
  const avatarInputRef = useRef<HTMLInputElement | null>(null);
  const pollCancelledRef = useRef(false);
  const routeState = useMemo(
    () => ((location.state as { outfitItemIds?: string[]; source?: string } | null) ?? null),
    [location.state],
  );
  const preselectedIds = useMemo(() => routeState?.outfitItemIds ?? [], [routeState]);
  const sourceLabel = routeState?.source ?? null;

  const [avatars, setAvatars] = useState<AvatarOut[]>([]);
  const [avatarsLoading, setAvatarsLoading] = useState(true);
  const [avatarError, setAvatarError] = useState<string | null>(null);
  const [avatarPickerOpen, setAvatarPickerOpen] = useState(false);
  const [selectedAvatarId, setSelectedAvatarId] = useState<string | null>(null);
  const [avatarUploadBusy, setAvatarUploadBusy] = useState(false);

  const [wardrobeItems, setWardrobeItems] = useState<WardrobeItemOut[]>([]);
  const [wardrobeLoading, setWardrobeLoading] = useState(true);
  const [wardrobeError, setWardrobeError] = useState<string | null>(null);
  const [selectedOutfitIds, setSelectedOutfitIds] = useState<string[]>(preselectedIds);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<EditDraft | null>(null);
  const [savingItem, setSavingItem] = useState(false);
  const [itemActionError, setItemActionError] = useState<string | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const [jobStatus, setJobStatus] = useState<JobStatus | null>(null);
  const [resultImagePath, setResultImagePath] = useState<string | null>(null);
  const [generateError, setGenerateError] = useState<string | null>(null);
  const [generateBusy, setGenerateBusy] = useState(false);
  const [shareState, setShareState] = useState<"idle" | "done" | "error">("idle");
  const [saveLookBusy, setSaveLookBusy] = useState(false);
  const [saveLookDone, setSaveLookDone] = useState(false);

  useEffect(() => {
    pollCancelledRef.current = false;
    return () => {
      pollCancelledRef.current = true;
    };
  }, []);

  useEffect(() => {
    let active = true;

    const loadAvatars = async () => {
      setAvatarsLoading(true);
      setAvatarError(null);
      try {
        const data = await listAvatars();
        if (!active) return;
        setAvatars(data.avatars);
      } catch (error) {
        if (!active) return;
        setAvatarError(error instanceof Error ? error.message : "Couldn't load your saved avatars.");
      } finally {
        if (active) setAvatarsLoading(false);
      }
    };

    void loadAvatars();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    const loadWardrobe = async () => {
      setWardrobeLoading(true);
      setWardrobeError(null);
      try {
        const data = await listWardrobeItems({ limit: 100 });
        if (!active) return;
        setWardrobeItems(data.items);
      } catch (error) {
        if (!active) return;
        setWardrobeError(error instanceof Error ? error.message : "Couldn't load your wardrobe.");
      } finally {
        if (active) setWardrobeLoading(false);
      }
    };

    void loadWardrobe();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (avatars.length === 0) {
      setSelectedAvatarId(null);
      return;
    }

    setSelectedAvatarId((current) => {
      if (current && avatars.some((avatar) => avatar.id === current)) return current;
      return avatars.find((avatar) => avatar.is_default)?.id ?? avatars[0]?.id ?? null;
    });
  }, [avatars]);

  const readyWardrobeItems = useMemo(
    () => wardrobeItems.filter((item) => item.status === "ready"),
    [wardrobeItems],
  );

  useEffect(() => {
    if (readyWardrobeItems.length === 0) {
      setSelectedOutfitIds([]);
      return;
    }

    setSelectedOutfitIds((current) => {
      const next = current.filter((id) => readyWardrobeItems.some((item) => item.id === id));
      if (next.length > 0) return next;

      const seededRouteItems = preselectedIds.filter((id) => readyWardrobeItems.some((item) => item.id === id));
      if (seededRouteItems.length > 0) return seededRouteItems.slice(0, 4);

      try {
        const raw = localStorage.getItem("tryon_last_job");
        if (raw) {
          const parsed = JSON.parse(raw) as { outfitItemIds?: string[] };
          if (Array.isArray(parsed.outfitItemIds) && parsed.outfitItemIds.length > 0) {
            const validSaved = parsed.outfitItemIds.filter((id) =>
              readyWardrobeItems.some((item) => item.id === id)
            );
            if (validSaved.length > 0) return validSaved;
          }
        }
      } catch {
        // ignore storage errors
      }

      return readyWardrobeItems.slice(0, 3).map((item) => item.id);
    });
  }, [preselectedIds, readyWardrobeItems]);

  useEffect(() => {
    let active = true;

    const restoreLastJob = async () => {
      try {
        const raw = localStorage.getItem("tryon_last_job");
        if (!raw) return;
        const parsed = JSON.parse(raw) as { jobId?: string; avatarId?: string };
        if (!parsed.jobId) return;

        setJobId(parsed.jobId);
        if (parsed.avatarId && avatars.some((a) => a.id === parsed.avatarId)) {
          setSelectedAvatarId(parsed.avatarId);
        }

        const data = await getVisualizeJob(parsed.jobId);
        if (!active) return;

        setJobStatus(data.status);
        setResultImagePath(data.result_image_path);
        setGenerateError(data.error_message);

        if (data.status === "processing") {
          setGenerateBusy(true);
          await pollVisualizeJob(parsed.jobId);
          if (active) setGenerateBusy(false);
        }
      } catch {
        // ignore load errors
      }
    };

    if (!wardrobeLoading && avatars.length > 0) {
      void restoreLastJob();
    }

    return () => {
      active = false;
    };
  }, [wardrobeLoading, avatars]);

  const outfitItems = useMemo(
    () =>
      selectedOutfitIds
        .map((id) => readyWardrobeItems.find((item) => item.id === id))
        .filter((item): item is WardrobeItemOut => Boolean(item)),
    [readyWardrobeItems, selectedOutfitIds],
  );

  const selectedItem = useMemo(
    () => wardrobeItems.find((item) => item.id === selectedItemId) ?? null,
    [selectedItemId, wardrobeItems],
  );

  const selectedAvatar = useMemo(
    () => avatars.find((avatar) => avatar.id === selectedAvatarId) ?? null,
    [avatars, selectedAvatarId],
  );

  const resultImageUrl = useMemo(
    () => (resultImagePath ? wardrobeImageUrl(resultImagePath) : null),
    [resultImagePath],
  );

  const resetResultState = () => {
    setJobId(null);
    setJobStatus(null);
    setResultImagePath(null);
    setGenerateError(null);
    setShareState("idle");
    setSaveLookDone(false);
    try {
      localStorage.removeItem("tryon_last_job");
    } catch {
      // ignore
    }
  };

  const openAvatarUpload = () => {
    avatarInputRef.current?.click();
  };

  const handleAvatarUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setAvatarUploadBusy(true);
    setAvatarError(null);

    try {
      const avatar = await uploadAvatar(file, file.name.replace(/\.[^.]+$/, ""));
      setAvatars((current) => {
        const next = [avatar, ...current.filter((entry) => entry.id !== avatar.id)];
        return next.sort((left, right) => {
          if (left.is_default !== right.is_default) return left.is_default ? -1 : 1;
          return new Date(right.created_at).getTime() - new Date(left.created_at).getTime();
        });
      });
      setSelectedAvatarId(avatar.id);
      setAvatarPickerOpen(false);
      resetResultState();
    } catch (error) {
      setAvatarError(error instanceof Error ? error.message : "Couldn't upload your avatar.");
    } finally {
      setAvatarUploadBusy(false);
    }
  };

  const handleAddItem = (itemId: string) => {
    setSelectedOutfitIds((current) => (current.includes(itemId) || current.length >= 4 ? current : [...current, itemId]));
    resetResultState();
  };

  const handleRemoveFromOutfit = (itemId: string) => {
    setSelectedOutfitIds((current) => current.filter((id) => id !== itemId));
    if (selectedItemId === itemId) {
      setSelectedItemId(null);
      setEditingId(null);
      setDraft(null);
    }
    resetResultState();
  };

  const handleSelectItem = (item: WardrobeItemOut) => {
    setSelectedItemId(item.id);
    setEditingId(null);
    setDraft(null);
    setItemActionError(null);
  };

  const handleEditItem = (item: WardrobeItemOut) => {
    setSelectedItemId(item.id);
    setEditingId(item.id);
    setDraft(createDraft(item));
    setItemActionError(null);
  };

  const handleDeleteItem = async (item: WardrobeItemOut) => {
    try {
      await deleteWardrobeItem(item.id);
      setWardrobeItems((current) => current.filter((entry) => entry.id !== item.id));
      setSelectedOutfitIds((current) => current.filter((id) => id !== item.id));
      if (selectedItemId === item.id) {
        setSelectedItemId(null);
        setEditingId(null);
        setDraft(null);
      }
      resetResultState();
    } catch (error) {
      setItemActionError(error instanceof Error ? error.message : "Failed to delete item.");
    }
  };

  const handleSaveItem = async () => {
    if (!draft) return;

    setSavingItem(true);
    setItemActionError(null);

    try {
      const updated = await updateWardrobeItem(draft.id, {
        name: draft.name.trim() || null,
        category: draft.category || null,
        color: draft.color.trim() || null,
        material: draft.material.trim() || null,
        season: draft.season.trim() || null,
        occasion_tags: draft.occasion_tags,
      });

      setWardrobeItems((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      setEditingId(null);
      setDraft(null);
      resetResultState();
    } catch (error) {
      setItemActionError(error instanceof Error ? error.message : "Failed to save changes.");
    } finally {
      setSavingItem(false);
    }
  };

  const toggleOccasion = (tag: OccasionTag) => {
    setDraft((current) => {
      if (!current) return current;
      const hasTag = current.occasion_tags.includes(tag);
      return {
        ...current,
        occasion_tags: hasTag
          ? current.occasion_tags.filter((entry) => entry !== tag)
          : [...current.occasion_tags, tag],
      };
    });
  };

  const pollVisualizeJob = async (submittedJobId: string) => {
    while (!pollCancelledRef.current) {
      const data = await getVisualizeJob(submittedJobId);
      setJobStatus(data.status);
      setResultImagePath(data.result_image_path);
      setGenerateError(data.error_message);

      if (data.status === "complete" || data.status === "failed") {
        return;
      }

      await delay(POLL_INTERVAL_MS);
    }
  };

  const handleGenerate = async () => {
    if (!selectedAvatarId) {
      setAvatarError("Upload or choose an avatar before generating a try-on preview.");
      return;
    }

    if (selectedOutfitIds.length === 0) {
      setGenerateError("Choose at least one ready wardrobe item before generating a try-on.");
      return;
    }

    setGenerateBusy(true);
    setGenerateError(null);
    setJobStatus("processing");
    setResultImagePath(null);
    setShareState("idle");

    try {
      const submitted = await submitVisualizeJob({
        avatar_id: selectedAvatarId,
        outfit_item_ids: selectedOutfitIds,
      });
      setJobId(submitted.job_id);
      setJobStatus(submitted.status);
      try {
        localStorage.setItem(
          "tryon_last_job",
          JSON.stringify({
            jobId: submitted.job_id,
            outfitItemIds: selectedOutfitIds,
            avatarId: selectedAvatarId,
          })
        );
      } catch {
        // ignore
      }
      await pollVisualizeJob(submitted.job_id);
    } catch (error) {
      setGenerateError(error instanceof Error ? error.message : "Failed to start visualization.");
      setJobStatus("failed");
    } finally {
      setGenerateBusy(false);
    }
  };

  const handleDownloadResult = () => {
    if (!resultImageUrl) return;
    const link = document.createElement("a");
    link.href = resultImageUrl;
    link.download = `${jobId ?? "try-on-result"}.png`;
    document.body.appendChild(link);
    link.click();
    link.remove();
  };

  const handleShareResult = async () => {
    if (!resultImageUrl) return;
    try {
      await navigator.clipboard.writeText(resultImageUrl);
      setShareState("done");
    } catch {
      setShareState("error");
    }
  };

  const handleSaveLook = async () => {
    if (outfitItems.length === 0) return;
    const defaultName = sourceLabel ?? "Saved look";
    const suggestedName = window.prompt("Name this saved look", defaultName);
    if (!suggestedName || !suggestedName.trim()) return;

    setSaveLookBusy(true);
    setGenerateError(null);
    try {
      await createSavedLook({
        name: suggestedName.trim(),
        outfit_item_ids: outfitItems.map((item) => item.id),
      });
      setSaveLookDone(true);
    } catch (error) {
      setGenerateError(error instanceof Error ? error.message : "Couldn't save this look.");
    } finally {
      setSaveLookBusy(false);
    }
  };

  const previewMessage =
    jobStatus === "processing"
      ? "Generating your try-on preview…"
      : generateError
        ? "Unable to generate preview. Please try selecting different items or avatar."
        : "Generate a try-on preview using your saved avatar and selected wardrobe pieces.";


  return (
    <main className="page-surface">
      <header className="topbar">
        <div>
          <h1>Virtual Try-On</h1>
          <p>Generate a real try-on preview from your saved avatar and wardrobe.</p>
        </div>
      </header>

      <div className="content-pad tryon-shell">
        <section className="panel tryon-profile-card">
          <input
            ref={avatarInputRef}
            accept="image/png,image/jpeg"
            hidden
            type="file"
            onChange={handleAvatarUpload}
          />
          <div className="tryon-profile-copy">
            <div className="tryon-profile-thumb image-tile">
              {selectedAvatar ? <img src={wardrobeImageUrl(selectedAvatar.image_path)} alt={selectedAvatar.label ?? "Saved avatar"} /> : null}
            </div>
            <div>
              <strong>
                {avatarsLoading ? "Loading your avatar…" : selectedAvatar ? "Your avatar is ready" : "Add an avatar to continue"}
              </strong>
              <span>
                {avatarsLoading
                  ? "Fetching your saved try-on profiles"
                  : selectedAvatar
                    ? `${selectedAvatar.is_default ? "Default avatar" : "Selected avatar"} used for this visualization`
                    : "Upload a JPEG or PNG body photo before generating a result"}
              </span>
            </div>
          </div>
          <div className="tryon-profile-actions">
            <button
              className="btn secondary"
              disabled={avatarsLoading || avatarUploadBusy}
              type="button"
              onClick={() => {
                if (avatars.length === 0) {
                  openAvatarUpload();
                } else {
                  setAvatarPickerOpen(true);
                }
              }}
            >
              {avatarUploadBusy ? "Uploading…" : avatars.length > 0 ? "Change Avatar" : "Upload Avatar"}
            </button>
            <button className="btn ghost" type="button" onClick={() => navigate("/profile")}>
              Manage in Settings
            </button>
          </div>
        </section>

        {avatarError ? (
          <div className="chat-error" role="alert">
            {avatarError}
          </div>
        ) : null}

        {wardrobeError ? (
          <div className="chat-error" role="alert">
            {wardrobeError}
          </div>
        ) : null}

        <div className="tryon-step-row">
          <button className="tryon-step" data-active="true" type="button">
            1. Select Outfit
          </button>
          <button
            className="tryon-step"
            data-active={jobStatus === "processing" || jobStatus === "complete" ? "true" : "false"}
            disabled={avatarsLoading || wardrobeLoading || avatarUploadBusy || generateBusy}
            type="button"
            onClick={() => void handleGenerate()}
          >
            {generateBusy || jobStatus === "processing" ? "2. Generating…" : "2. Generate"}
          </button>
        </div>

        <div className="tryon-layout-grid">
          <aside className="tryon-outfit-column">
            <div className="section-title-row">
              <p className="section-kicker">Selected Outfit</p>
            </div>

            {sourceLabel ? <p className="tryon-source-label">From saved look: {sourceLabel}</p> : null}

            {wardrobeLoading ? (
              <div className="panel tryon-empty-state">
                <strong>Loading wardrobe items…</strong>
              </div>
            ) : outfitItems.length === 0 ? (
              <div className="panel tryon-empty-state">
                <strong>No outfit items selected</strong>
                <span>Choose ready wardrobe items before you generate a try-on.</span>
                <Link className="btn secondary" to="/wardrobe">
                  Open Wardrobe
                </Link>
              </div>
            ) : (
              <div className="tryon-outfit-list">
                {outfitItems.map((item) => (
                  <div className="tryon-outfit-card" key={item.id}>
                    <button className="tryon-outfit-card-button" type="button" onClick={() => handleSelectItem(item)}>
                      <div className="image-tile">
                        <img src={wardrobeImageUrl(item.image_path)} alt={item.name ?? item.category ?? "Wardrobe item"} />
                      </div>
                      <div>
                        <small>{formatCategory(item.category)}</small>
                        <strong>{item.name ?? formatCategory(item.category)}</strong>
                      </div>
                    </button>
                    <button className="btn ghost tryon-remove-button" type="button" onClick={() => handleRemoveFromOutfit(item.id)}>
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            )}

            <button
              className="btn secondary tryon-wide-button"
              disabled={wardrobeLoading || readyWardrobeItems.length === 0}
              type="button"
              onClick={() => setPickerOpen(true)}
            >
              Choose Different Items
            </button>
          </aside>

          <section className="tryon-results-single">
            <div className="section-title-row">
              <p className="section-kicker">Generated Result</p>
            </div>
            <div className="tryon-preview-panel image-tile">
              {resultImageUrl ? (
                <img src={resultImageUrl} alt="Generated try-on result" />
              ) : (
                <div className="tryon-preview-placeholder">{previewMessage}</div>
              )}
            </div>
          </section>

        </div>

        <div className="tryon-bottom-bar">
          <div className="tryon-result-meta">
            {jobStatus === "complete" ? <span className="tryon-success-copy">Try-on ready</span> : null}
            {shareState === "done" ? <span className="tryon-success-copy">Result link copied</span> : null}
            {saveLookDone ? <span className="tryon-success-copy">Look saved</span> : null}
            {shareState === "error" ? <span className="chat-error">Couldn’t copy the result link.</span> : null}
          </div>
          <div className="tryon-bottom-actions">
            <button className="btn secondary" disabled={outfitItems.length === 0 || saveLookBusy} type="button" onClick={() => void handleSaveLook()}>
              {saveLookDone ? "Saved Look ✓" : saveLookBusy ? "Saving…" : "Save Look"}
            </button>
            <button className="btn" disabled={!resultImageUrl} type="button" onClick={handleDownloadResult}>
              Save Result
            </button>
            <button className="btn secondary" disabled={!resultImageUrl} type="button" onClick={() => void handleShareResult()}>
              Share Result
            </button>
          </div>
        </div>
      </div>

      {pickerOpen ? (
        <div className="tryon-picker-overlay" role="dialog" aria-modal="true">
          <div className="tryon-picker-modal">
            <div className="section-title-row">
              <p className="section-kicker">Choose Different Items</p>
              <button className="btn secondary" type="button" onClick={() => setPickerOpen(false)}>
                Close
              </button>
            </div>

            {readyWardrobeItems.length === 0 ? (
              <div className="tryon-avatar-empty">
                <strong>No ready wardrobe items yet</strong>
                <span>Upload items first, then come back to generate a try-on.</span>
                <Link className="btn" to="/wardrobe">
                  Go to Wardrobe
                </Link>
              </div>
            ) : (
              <div className="tryon-picker-list">
                {readyWardrobeItems.map((item) => {
                  const alreadyAdded = selectedOutfitIds.includes(item.id);

                  return (
                    <article className="tryon-picker-item" key={item.id}>
                      <div className="image-tile">
                        <img src={wardrobeImageUrl(item.image_path)} alt={item.name ?? item.category ?? "Wardrobe item"} />
                      </div>
                      <div className="tryon-picker-copy">
                        <strong>{item.name ?? formatCategory(item.category)}</strong>
                        <span>{formatCategory(item.category)} · {item.color ?? "Color not set"}</span>
                      </div>
                      {!alreadyAdded ? (
                        <button className="btn" type="button" onClick={() => handleAddItem(item.id)}>
                          Add
                        </button>
                      ) : (
                        <span className="tryon-picker-added">Added</span>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      ) : null}

      {avatarPickerOpen ? (
        <div className="tryon-picker-overlay" role="dialog" aria-modal="true">
          <div className="tryon-picker-modal">
            <div className="section-title-row">
              <p className="section-kicker">Choose an Avatar</p>
              <button className="btn secondary" type="button" onClick={() => setAvatarPickerOpen(false)}>
                Close
              </button>
            </div>

            {avatars.length === 0 ? (
              <div className="tryon-avatar-empty">
                <strong>No saved avatars yet</strong>
                <span>Upload a full-body JPEG or PNG to start generating try-on previews.</span>
                <button className="btn" disabled={avatarUploadBusy} type="button" onClick={openAvatarUpload}>
                  {avatarUploadBusy ? "Uploading…" : "Upload Avatar"}
                </button>
              </div>
            ) : (
              <div className="avatar-row">
                {avatars.map((avatar) => (
                  <button
                    className="avatar-card tryon-avatar-card"
                    data-active={avatar.id === selectedAvatarId}
                    key={avatar.id}
                    type="button"
                    onClick={() => {
                      setSelectedAvatarId(avatar.id);
                      setAvatarPickerOpen(false);
                      resetResultState();
                    }}
                  >
                    <img src={wardrobeImageUrl(avatar.image_path)} alt={avatar.label ?? "Saved avatar"} />
                    <span>{avatar.label ?? (avatar.is_default ? "Default avatar" : "Saved avatar")}</span>
                  </button>
                ))}

                <button className="avatar-new tryon-avatar-add" disabled={avatarUploadBusy} type="button" onClick={openAvatarUpload}>
                  {avatarUploadBusy ? "…" : "+"}
                </button>
              </div>
            )}
          </div>
        </div>
      ) : null}

      {selectedItem ? (
        <div className="tryon-item-overlay" role="dialog" aria-modal="true">
          <div className="tryon-item-modal">
            <div className="section-title-row">
              <div>
                <p className="section-kicker">Outfit Item</p>
                <h2 className="tryon-item-title">{selectedItem.name ?? formatCategory(selectedItem.category)}</h2>
              </div>
              <div className="tryon-item-actions">
                <button className="btn secondary" type="button" onClick={() => handleEditItem(selectedItem)}>
                  Edit / Override tags
                </button>
                <button className="btn ghost wardrobe-delete-button" type="button" onClick={() => void handleDeleteItem(selectedItem)}>
                  Delete
                </button>
                <button className="btn" type="button" onClick={() => { setSelectedItemId(null); setEditingId(null); setDraft(null); }}>
                  Close
                </button>
              </div>
            </div>

            <div className="tryon-item-grid">
              <div className="wardrobe-detail-image">
                <img
                  src={wardrobeImageUrl(selectedItem.image_path)}
                  alt={selectedItem.name ?? selectedItem.category ?? "Wardrobe item"}
                />
              </div>

              <div>
                <div className="wardrobe-card-tags wardrobe-detail-tags">
                  {selectedItem.occasion_tags.map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                </div>

                <div className="wardrobe-detail-panel">
                  {[
                    ["Status", selectedItem.status],
                    ["Category", selectedItem.category ?? "Not yet tagged"],
                    ["Color", selectedItem.color ?? "Not yet tagged"],
                    ["Material", selectedItem.material ?? "Not set"],
                    ["Season", selectedItem.season ?? "Not set"],
                    ["Added on", new Date(selectedItem.created_at).toLocaleDateString()],
                  ].map(([label, value]) => (
                    <div className="wardrobe-detail-row" key={label}>
                      <span>{label}</span>
                      <strong>{value}</strong>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {itemActionError ? <p className="wardrobe-error">{itemActionError}</p> : null}
          </div>
        </div>
      ) : null}

      {editingId && draft ? (
        <div className="wardrobe-edit-overlay" role="dialog" aria-modal="true">
          <div className="wardrobe-edit-modal">
            <div className="wardrobe-section-header">
              <div>
                <p className="wardrobe-eyebrow">Override auto-generated tags</p>
                <h2>{draft.name || "Edit item"}</h2>
              </div>
              <button
                className="wardrobe-ghost-button"
                type="button"
                onClick={() => {
                  setEditingId(null);
                  setDraft(null);
                  setItemActionError(null);
                }}
              >
                Cancel
              </button>
            </div>

            <p className="wardrobe-edit-hint">
              Correct the AI-generated wardrobe tags below. These changes apply everywhere in your closet.
            </p>

            <div className="wardrobe-edit-grid">
              <label>
                <span>Name</span>
                <input value={draft.name} onChange={(event) => setDraft((current) => (current ? { ...current, name: event.target.value } : current))} />
              </label>
              <label>
                <span>Category</span>
                <select
                  value={draft.category}
                  onChange={(event) => setDraft((current) => (current ? { ...current, category: event.target.value as GarmentCategory } : current))}
                >
                  <option value="">Unset</option>
                  {ALL_CATEGORIES.map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Color</span>
                <input value={draft.color} onChange={(event) => setDraft((current) => (current ? { ...current, color: event.target.value } : current))} />
              </label>
              <label>
                <span>Material</span>
                <input
                  value={draft.material}
                  onChange={(event) => setDraft((current) => (current ? { ...current, material: event.target.value } : current))}
                />
              </label>
              <label>
                <span>Season</span>
                <input value={draft.season} onChange={(event) => setDraft((current) => (current ? { ...current, season: event.target.value } : current))} />
              </label>
              <label className="wardrobe-edit-grid-wide">
                <span>Occasion tags</span>
                <div className="wardrobe-chip-row">
                  {ALL_OCCASIONS.map((tag) => (
                    <button
                      key={tag}
                      type="button"
                      className="wardrobe-chip"
                      data-active={draft.occasion_tags.includes(tag)}
                      onClick={() => toggleOccasion(tag)}
                    >
                      {tag}
                    </button>
                  ))}
                </div>
              </label>
            </div>

            {itemActionError ? <p className="wardrobe-error">{itemActionError}</p> : null}

            <div className="wardrobe-edit-actions">
              <button className="btn" disabled={savingItem} type="button" onClick={() => void handleSaveItem()}>
                {savingItem ? "Saving…" : "Save changes"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </main>
  );
}

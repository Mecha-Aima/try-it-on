import { authClient } from "../auth";
import type {
  GarmentCategory,
  OccasionTag,
  WardrobeItemOut,
  WardrobeItemUpdateRequest,
  WardrobeListResponse,
  WardrobeUploadResponse,
} from "../types/api";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

interface ListWardrobeParams {
  category?: GarmentCategory | "all";
  occasion?: OccasionTag | "all";
  limit?: number;
  offset?: number;
}

export async function getAuthHeader(): Promise<HeadersInit> {
  try {
    const res = await authClient.token();
    const token = res?.data?.token || (res as any)?.token;
    return token ? { Authorization: `Bearer ${token}` } : {};
  } catch {
    // Return empty headers if no token/session exists so dev fallback works gracefully
    return {};
  }
}

export async function parseApiError(response: Response): Promise<Error> {
  try {
    const body = await response.json();
    const message =
      (typeof body?.detail === "string" ? body.detail : null) ||
      body?.error?.message ||
      body?.detail?.error?.message ||
      response.statusText ||
      `HTTP ${response.status}`;
    return new Error(message);
  } catch {
    return new Error(response.statusText || `HTTP ${response.status}`);
  }
}


export async function listWardrobeItems({
  category = "all",
  occasion = "all",
  limit = 100,
  offset = 0,
}: ListWardrobeParams = {}): Promise<WardrobeListResponse> {
  const url = new URL("/wardrobe/items", API_BASE_URL);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));

  if (category !== "all") url.searchParams.set("category", category);
  if (occasion !== "all") url.searchParams.set("occasion", occasion);

  const response = await fetch(url, {
    headers: await getAuthHeader(),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<WardrobeListResponse>;
}

export async function uploadWardrobeItem(file: File): Promise<WardrobeItemOut> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(new URL("/wardrobe/upload", API_BASE_URL), {
    method: "POST",
    headers: await getAuthHeader(),
    body: formData,
  });

  if (!response.ok) throw await parseApiError(response);

  const data = (await response.json()) as WardrobeUploadResponse;
  return data.item;
}

export async function updateWardrobeItem(
  itemId: string,
  update: WardrobeItemUpdateRequest,
): Promise<WardrobeItemOut> {
  const response = await fetch(new URL(`/wardrobe/items/${itemId}`, API_BASE_URL), {
    method: "PATCH",
    headers: {
      ...(await getAuthHeader()),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(update),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<WardrobeItemOut>;
}

export async function deleteWardrobeItem(itemId: string): Promise<void> {
  const response = await fetch(new URL(`/wardrobe/items/${itemId}`, API_BASE_URL), {
    method: "DELETE",
    headers: await getAuthHeader(),
  });

  if (!response.ok && response.status !== 204) throw await parseApiError(response);
}

export function wardrobeImageUrl(imagePath: string, version?: string | null): string {
  const appendVersion = (urlString: string) => {
    if (!version) return urlString;
    const url = new URL(urlString);
    url.searchParams.set("v", version);
    return url.toString();
  };

  if (imagePath.startsWith("http") || imagePath.startsWith("blob:") || imagePath.startsWith("data:")) {
    return appendVersion(imagePath);
  }

  const normalized = imagePath.replaceAll("\\", "/");
  const uploadsIndex = normalized.indexOf("uploads/");
  const publicPath = uploadsIndex >= 0 ? normalized.slice(uploadsIndex) : normalized.replace(/^\.?\//, "");

  return appendVersion(new URL(`/${publicPath}`, API_BASE_URL).toString());
}

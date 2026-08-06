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

type SessionData = {
  access_token?: string;
  accessToken?: string;
  token?: string;
  session?: {
    access_token?: string;
    accessToken?: string;
  };
};

interface ListWardrobeParams {
  category?: GarmentCategory | "all";
  occasion?: OccasionTag | "all";
  limit?: number;
  offset?: number;
}

export async function getAuthHeader(): Promise<HeadersInit> {
  const result = (await authClient.getSession()) as { data?: SessionData | null };
  const session = result.data;
  const token =
    session?.access_token ||
    session?.accessToken ||
    session?.token ||
    session?.session?.access_token ||
    session?.session?.accessToken;

  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function parseApiError(response: Response): Promise<Error> {
  try {
    const body = await response.json();
    const message = body?.error?.message || body?.detail?.error?.message || response.statusText;
    return new Error(message);
  } catch {
    return new Error(response.statusText);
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

export function wardrobeImageUrl(imagePath: string): string {
  if (imagePath.startsWith("http") || imagePath.startsWith("blob:") || imagePath.startsWith("data:")) {
    return imagePath;
  }

  const normalized = imagePath.replaceAll("\\", "/");
  const uploadsIndex = normalized.indexOf("uploads/");
  const publicPath = uploadsIndex >= 0 ? normalized.slice(uploadsIndex) : normalized.replace(/^\.?\//, "");

  return new URL(`/${publicPath}`, API_BASE_URL).toString();
}

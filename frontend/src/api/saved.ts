import type { SavedLookCreateRequest, SavedLookListResponse, SavedLookOut } from "../types/api";
import { API_BASE_URL, getAuthHeader, parseApiError } from "./wardrobe";

export async function listSavedLooks(): Promise<SavedLookListResponse> {
  const response = await fetch(new URL("/saved-looks", API_BASE_URL), {
    headers: await getAuthHeader(),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<SavedLookListResponse>;
}

export async function createSavedLook(body: SavedLookCreateRequest): Promise<SavedLookOut> {
  const response = await fetch(new URL("/saved-looks", API_BASE_URL), {
    method: "POST",
    headers: {
      ...(await getAuthHeader()),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<SavedLookOut>;
}

export async function deleteSavedLook(savedLookId: string): Promise<void> {
  const response = await fetch(new URL(`/saved-looks/${savedLookId}`, API_BASE_URL), {
    method: "DELETE",
    headers: await getAuthHeader(),
  });

  if (!response.ok && response.status !== 204) throw await parseApiError(response);
}

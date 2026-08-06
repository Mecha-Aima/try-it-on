import type { AvatarListResponse, AvatarOut } from "../types/api";
import { API_BASE_URL, getAuthHeader, parseApiError } from "./wardrobe";

export async function listAvatars(): Promise<AvatarListResponse> {
  const response = await fetch(new URL("/avatar", API_BASE_URL), {
    headers: await getAuthHeader(),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<AvatarListResponse>;
}

export async function uploadAvatar(file: File, label?: string): Promise<AvatarOut> {
  const formData = new FormData();
  formData.append("file", file);
  if (label && label.trim()) {
    formData.append("label", label.trim());
  }

  const response = await fetch(new URL("/avatar", API_BASE_URL), {
    method: "POST",
    headers: await getAuthHeader(),
    body: formData,
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<AvatarOut>;
}

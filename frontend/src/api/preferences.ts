import type { UserPreferencesOut, UserPreferencesUpdateRequest } from "../types/api";
import { API_BASE_URL, getAuthHeader, parseApiError } from "./wardrobe";

export async function getUserPreferences(): Promise<UserPreferencesOut> {
  const response = await fetch(new URL("/users/me/preferences", API_BASE_URL), {
    headers: await getAuthHeader(),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<UserPreferencesOut>;
}

export async function updateUserPreferences(body: UserPreferencesUpdateRequest): Promise<UserPreferencesOut> {
  const response = await fetch(new URL("/users/me/preferences", API_BASE_URL), {
    method: "PUT",
    headers: {
      ...(await getAuthHeader()),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<UserPreferencesOut>;
}

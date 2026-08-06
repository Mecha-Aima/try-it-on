import type {
  AnchorMatchResponse,
  ChatMessageResponse,
} from "../types/api";
import { API_BASE_URL, getAuthHeader } from "./wardrobe";

async function parseApiError(response: Response): Promise<Error> {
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


/** Send a styling prompt; returns the assistant message with an outfit card or a no-match text. */
export async function sendChatMessage(message: string): Promise<ChatMessageResponse> {
  const response = await fetch(new URL("/chat/message", API_BASE_URL), {
    method: "POST",
    headers: {
      ...(await getAuthHeader()),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ message }),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<ChatMessageResponse>;
}

/** Find wardrobe items that complement the given anchor item. */
export async function anchorMatch(
  anchorItemId: string,
  query?: string,
): Promise<AnchorMatchResponse> {
  const response = await fetch(new URL("/chat/anchor", API_BASE_URL), {
    method: "POST",
    headers: {
      ...(await getAuthHeader()),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ anchor_item_id: anchorItemId, query: query ?? null }),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<AnchorMatchResponse>;
}

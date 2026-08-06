import type {
  AnchorMatchResponse,
  ChatMessageResponse,
} from "../types/api";
import { authClient } from "../auth";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

type SessionData = {
  access_token?: string;
  accessToken?: string;
  token?: string;
  session?: {
    access_token?: string;
    accessToken?: string;
  };
};

async function getAuthHeader(): Promise<HeadersInit> {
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

async function parseApiError(response: Response): Promise<Error> {
  try {
    const body = await response.json();
    const message = body?.error?.message || body?.detail?.error?.message || response.statusText;
    return new Error(message);
  } catch {
    return new Error(response.statusText);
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

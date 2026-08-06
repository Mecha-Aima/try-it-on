import type {
  AnchorMatchResponse,
  ChatAttachmentResponse,
  ChatMessageRequest,
  ChatMessageResponse,
  ChatThreadDetailResponse,
  ChatThreadListResponse,
  ChatThreadOut,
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

/** List past chat threads for the user. */
export async function listChatThreads(): Promise<ChatThreadListResponse> {
  const response = await fetch(new URL("/chat/threads", API_BASE_URL), {
    headers: await getAuthHeader(),
  });
  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<ChatThreadListResponse>;
}

/** Create a new chat thread session. */
export async function createChatThread(): Promise<ChatThreadOut> {
  const response = await fetch(new URL("/chat/threads", API_BASE_URL), {
    method: "POST",
    headers: await getAuthHeader(),
  });
  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<ChatThreadOut>;
}

/** Get full details and message history for a chat thread. */
export async function getChatThread(threadId: string): Promise<ChatThreadDetailResponse> {
  const response = await fetch(new URL(`/chat/threads/${threadId}`, API_BASE_URL), {
    headers: await getAuthHeader(),
  });
  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<ChatThreadDetailResponse>;
}

/** Delete a chat thread. */
export async function deleteChatThread(threadId: string): Promise<void> {
  const response = await fetch(new URL(`/chat/threads/${threadId}`, API_BASE_URL), {
    method: "DELETE",
    headers: await getAuthHeader(),
  });
  if (!response.ok) throw await parseApiError(response);
}

/** Upload an external clothing photo for chat prompt attachment. */
export async function uploadChatAttachment(file: File): Promise<ChatAttachmentResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(new URL("/chat/upload-attachment", API_BASE_URL), {
    method: "POST",
    headers: await getAuthHeader(),
    body: formData,
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<ChatAttachmentResponse>;
}

/** Send a styling prompt; returns the assistant message with optional outfit card or conversational response. */
export async function sendChatMessage(
  params: string | { message: string; thread_id?: string | null; anchor_item_id?: string | null; attachment_image_path?: string | null }
): Promise<ChatMessageResponse> {
  const payload: ChatMessageRequest =
    typeof params === "string"
      ? { message: params }
      : {
          message: params.message,
          thread_id: params.thread_id ?? null,
          anchor_item_id: params.anchor_item_id ?? null,
          attachment_image_path: params.attachment_image_path ?? null,
        };

  const response = await fetch(new URL("/chat/message", API_BASE_URL), {
    method: "POST",
    headers: {
      ...(await getAuthHeader()),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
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

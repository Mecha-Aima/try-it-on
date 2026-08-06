import type { VisualizeRequest, VisualizeResponse } from "../types/api";
import { API_BASE_URL, getAuthHeader, parseApiError } from "./wardrobe";

export async function submitVisualizeJob(body: VisualizeRequest): Promise<VisualizeResponse> {
  const response = await fetch(new URL("/visualize", API_BASE_URL), {
    method: "POST",
    headers: {
      ...(await getAuthHeader()),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<VisualizeResponse>;
}

export async function getVisualizeJob(jobId: string): Promise<VisualizeResponse> {
  const response = await fetch(new URL(`/visualize/${jobId}`, API_BASE_URL), {
    headers: await getAuthHeader(),
  });

  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<VisualizeResponse>;
}

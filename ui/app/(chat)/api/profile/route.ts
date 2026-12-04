import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

function authHeaders(accessToken?: string): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }
  return headers;
}

export async function GET() {
  const session = await auth();
  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  try {
    const response = await fetch(`${FASTAPI_URL}/api/profile`, {
      method: "GET",
      headers: authHeaders(session.user.accessToken),
    });
    if (!response.ok) {
      return new ChatSDKError("offline:chat").toResponse();
    }
    return Response.json(await response.json(), { status: 200 });
  } catch (error) {
    console.error("Profile GET proxy error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

export async function PUT(request: Request) {
  const session = await auth();
  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  try {
    const body = await request.json();
    const response = await fetch(`${FASTAPI_URL}/api/profile`, {
      method: "PUT",
      headers: authHeaders(session.user.accessToken),
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      return new ChatSDKError("bad_request:api").toResponse();
    }
    return Response.json(await response.json(), { status: 200 });
  } catch (error) {
    console.error("Profile PUT proxy error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

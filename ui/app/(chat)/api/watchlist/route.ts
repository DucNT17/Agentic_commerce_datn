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
    const response = await fetch(`${FASTAPI_URL}/api/watchlist`, {
      method: "GET",
      headers: authHeaders(session.user.accessToken),
    });
    if (!response.ok) {
      return new ChatSDKError("offline:chat").toResponse();
    }
    const data = await response.json();
    return Response.json(data, { status: 200 });
  } catch (error) {
    console.error("Watchlist GET proxy error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

export async function POST(request: Request) {
  const session = await auth();
  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  try {
    const body = await request.json();
    const response = await fetch(`${FASTAPI_URL}/api/watchlist`, {
      method: "POST",
      headers: authHeaders(session.user.accessToken),
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      return new ChatSDKError("bad_request:api").toResponse();
    }
    const data = await response.json();
    return Response.json(data, { status: 201 });
  } catch (error) {
    console.error("Watchlist POST proxy error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

export async function DELETE(request: Request) {
  const session = await auth();
  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  const { searchParams } = new URL(request.url);
  const id = searchParams.get("id");
  if (!id) {
    return new ChatSDKError("bad_request:api").toResponse();
  }

  try {
    const response = await fetch(`${FASTAPI_URL}/api/watchlist/${id}`, {
      method: "DELETE",
      headers: authHeaders(session.user.accessToken),
    });
    if (!response.ok) {
      return new ChatSDKError("forbidden:chat").toResponse();
    }
    return Response.json({ deleted: true }, { status: 200 });
  } catch (error) {
    console.error("Watchlist DELETE proxy error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

function buildAuthHeaders(accessToken?: string): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }
  return headers;
}

export async function GET(request: Request) {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:document").toResponse();
  }

  const { searchParams } = new URL(request.url);
  const id = searchParams.get("id");

  if (!id) {
    return new ChatSDKError("bad_request:api").toResponse();
  }

  try {
    const response = await fetch(`${FASTAPI_URL}/api/documents/${id}`, {
      method: "GET",
      headers: buildAuthHeaders(session.user.accessToken),
    });

    if (response.status === 404) {
      return Response.json([], { status: 200 });
    }

    if (response.status === 403) {
      return new ChatSDKError("forbidden:document").toResponse();
    }

    if (!response.ok) {
      return new ChatSDKError("offline:chat").toResponse();
    }

    const doc = await response.json();
    const mapped = {
      id: doc.id,
      title: doc.title,
      content: doc.content ?? "",
      kind: "text" as const,
      createdAt: doc.created_at ? new Date(doc.created_at) : new Date(),
      userId: session.user.id,
    };

    return Response.json([mapped], { status: 200 });
  } catch (error) {
    console.error("Fetch document proxy error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

export async function POST() {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:document").toResponse();
  }

  return Response.json({ success: true }, { status: 200 });
}

export async function DELETE(request: Request) {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:document").toResponse();
  }

  const { searchParams } = new URL(request.url);
  const id = searchParams.get("id");

  if (!id) {
    return new ChatSDKError("bad_request:api").toResponse();
  }

  try {
    const response = await fetch(`${FASTAPI_URL}/api/documents/${id}`, {
      method: "DELETE",
      headers: buildAuthHeaders(session.user.accessToken),
    });

    if (!response.ok) {
      return new ChatSDKError("forbidden:document").toResponse();
    }

    return Response.json({ deleted: true }, { status: 200 });
  } catch (error) {
    console.error("Delete document proxy error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

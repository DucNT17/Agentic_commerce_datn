import type { NextRequest } from "next/server";
import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

export async function GET(request: NextRequest) {
  const { searchParams } = request.nextUrl;

  const limit = searchParams.get("limit") || "20";
  const page = searchParams.get("page") || "1";

  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  try {
    // Proxy to FastAPI
    const response = await fetch(
      `${FASTAPI_URL}/api/history?page=${page}&page_size=${limit}`,
      {
        method: "GET",
        headers: {
          "X-User-Id": session.user.id,
          Authorization: session.user.accessToken
            ? `Bearer ${session.user.accessToken}`
            : "",
        },
      }
    );

    if (!response.ok) {
      // Return empty list if FastAPI fails
      return Response.json({ chats: [], hasMore: false });
    }

    const data = await response.json();

    // Transform FastAPI response to ChatSDK format
    return Response.json({
      chats: data.chats || [],
      hasMore: data.has_more || false,
    });
  } catch (error) {
    console.error("History fetch error:", error);
    // Return empty list on error
    return Response.json({ chats: [], hasMore: false });
  }
}

export async function DELETE() {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  try {
    // TODO: Implement delete all chats via FastAPI
    return Response.json({ deletedCount: 0 }, { status: 200 });
  } catch (error) {
    console.error("Delete all chats error:", error);
    return Response.json({ error: "Failed to delete" }, { status: 500 });
  }
}

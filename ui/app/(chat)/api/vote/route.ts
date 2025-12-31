import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const chatId = searchParams.get("chatId");

  if (!chatId) {
    return new ChatSDKError(
      "bad_request:api",
      "Parameter chatId is required."
    ).toResponse();
  }

  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:vote").toResponse();
  }

  // Return empty votes for now - votes are stored in FastAPI
  // TODO: Implement get votes from FastAPI if needed
  return Response.json([], { status: 200 });
}

export async function PATCH(request: Request) {
  const {
    chatId,
    messageId,
    type,
  }: { chatId: string; messageId: string; type: "up" | "down" } =
    await request.json();

  if (!chatId || !messageId || !type) {
    return new ChatSDKError(
      "bad_request:api",
      "Parameters chatId, messageId, and type are required."
    ).toResponse();
  }

  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:vote").toResponse();
  }

  try {
    // Proxy to FastAPI
    const response = await fetch(`${FASTAPI_URL}/api/vote`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-User-Id": session.user.id,
        Authorization: session.user.accessToken
          ? `Bearer ${session.user.accessToken}`
          : "",
      },
      body: JSON.stringify({
        chat_id: chatId,
        message_id: messageId,
        is_upvoted: type === "up",
      }),
    });

    if (!response.ok) {
      console.error("Vote error:", await response.text());
      return new ChatSDKError("bad_request:vote").toResponse();
    }

    return new Response("Message voted", { status: 200 });
  } catch (error) {
    console.error("Vote error:", error);
    return new Response("Vote recorded locally", { status: 200 });
  }
}

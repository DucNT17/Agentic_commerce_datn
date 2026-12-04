import type { NextRequest } from "next/server";
import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";
import { postRequestBodySchema } from "./schema";

export const maxDuration = 120;

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

/**
 * Proxy chat requests to FastAPI backend
 */
export async function POST(request: NextRequest) {
  try {
    const json = await request.json();
    const requestBody = postRequestBodySchema.parse(json);

    const session = await auth();

    if (!session?.user) {
      return new ChatSDKError("unauthorized:chat").toResponse();
    }

    const { id, message, messages, selectedChatModel } = requestBody;

    // Build messages array for FastAPI
    const chatMessages = messages || (message ? [message] : []);

    // Prepare request body for FastAPI
    const fastapiBody: any = {
      messages: chatMessages.map((m: any) => ({
        role: m.role,
        content:
          m.content ||
          m.parts?.map((p: any) => p.text || "").join("") ||
          "",
      })),
      selected_chat_model: selectedChatModel,
    };

    // Only include id if it's a valid existing chat
    // If id is provided but it's a new chat, don't send it
    if (id) {
      fastapiBody.id = id;
    }

    // Proxy request to FastAPI
    const response = await fetch(`${FASTAPI_URL}/api/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-User-Id": session.user.id,
        "X-User-Email": session.user.email || "",
        Authorization: session.user.accessToken
          ? `Bearer ${session.user.accessToken}`
          : "",
      },
      body: JSON.stringify(fastapiBody),
    });

    if (!response.ok) {
      const errorText = await response.text();
      console.error("FastAPI error:", errorText);

      // If chat not found, it might be a new chat - try without id
      if (errorText.includes("Chat not found") && id) {
        console.log("Retrying without chat id for new chat...");
        delete fastapiBody.id;

        const retryResponse = await fetch(`${FASTAPI_URL}/api/chat`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-User-Id": session.user.id,
            "X-User-Email": session.user.email || "",
            Authorization: session.user.accessToken
              ? `Bearer ${session.user.accessToken}`
              : "",
          },
          body: JSON.stringify(fastapiBody),
        });

        if (!retryResponse.ok) {
          return new ChatSDKError("offline:chat").toResponse();
        }

        const chatId =
          retryResponse.headers.get("X-Chat-ID") || crypto.randomUUID();

        return new Response(retryResponse.body, {
          headers: {
            "Content-Type": "text/event-stream",
            "Cache-Control": "no-cache",
            Connection: "keep-alive",
            "X-Chat-ID": chatId,
          },
        });
      }

      return new ChatSDKError("offline:chat").toResponse();
    }

    // Get chat ID from response header if available
    const chatId = response.headers.get("X-Chat-ID") || id || crypto.randomUUID();

    // Stream SSE response back to client
    return new Response(response.body, {
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
        "X-Chat-ID": chatId,
      },
    });
  } catch (error) {
    console.error("Chat proxy error:", error);

    if (error instanceof ChatSDKError) {
      return error.toResponse();
    }

    return new ChatSDKError("offline:chat").toResponse();
  }
}

export async function DELETE(request: Request) {
  const { searchParams } = new URL(request.url);
  const id = searchParams.get("id");

  if (!id) {
    return new ChatSDKError("bad_request:api").toResponse();
  }

  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  try {
    const response = await fetch(`${FASTAPI_URL}/api/chat/${id}`, {
      method: "DELETE",
      headers: {
        "X-User-Id": session.user.id,
        Authorization: session.user.accessToken
          ? `Bearer ${session.user.accessToken}`
          : "",
      },
    });

    if (!response.ok) {
      return new ChatSDKError("forbidden:chat").toResponse();
    }

    return Response.json({ deleted: true }, { status: 200 });
  } catch (error) {
    console.error("Delete chat error:", error);
    return new ChatSDKError("offline:chat").toResponse();
  }
}

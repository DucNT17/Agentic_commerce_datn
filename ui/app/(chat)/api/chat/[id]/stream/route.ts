import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";

/**
 * Stream resume endpoint - Not used when using FastAPI backend.
 * FastAPI handles all streaming directly via SSE.
 * This endpoint returns 204 No Content as streaming is managed by FastAPI.
 */
export async function GET(
  _: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id: chatId } = await params;

  if (!chatId) {
    return new ChatSDKError("bad_request:api").toResponse();
  }

  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:chat").toResponse();
  }

  // When using FastAPI backend, streaming is handled directly
  // by the main /api/chat endpoint. This resume endpoint is not needed.
  return new Response(null, { status: 204 });
}

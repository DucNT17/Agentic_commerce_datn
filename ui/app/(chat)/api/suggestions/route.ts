import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";

// Stub route - suggestions are handled by FastAPI backend
export async function GET(request: Request) {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:suggestions").toResponse();
  }

  // Return empty array - suggestions handled by backend
  return Response.json([], { status: 200 });
}

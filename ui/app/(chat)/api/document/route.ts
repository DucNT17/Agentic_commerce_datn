import { auth } from "@/app/(auth)/auth";
import { ChatSDKError } from "@/lib/errors";

// Stub route - documents are handled by FastAPI backend
export async function GET(request: Request) {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:document").toResponse();
  }

  // Return empty array - documents handled by backend
  return Response.json([], { status: 200 });
}

export async function POST(request: Request) {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:document").toResponse();
  }

  // Return success - documents handled by backend
  return Response.json({ success: true }, { status: 200 });
}

export async function DELETE(request: Request) {
  const session = await auth();

  if (!session?.user) {
    return new ChatSDKError("unauthorized:document").toResponse();
  }

  // Return success - documents handled by backend
  return Response.json({ deleted: true }, { status: 200 });
}

"use server";

import { generateText, type UIMessage } from "ai";
import { cookies } from "next/headers";
import { auth } from "@/app/(auth)/auth";
import type { VisibilityType } from "@/components/visibility-selector";
import { titlePrompt } from "@/lib/ai/prompts";
import { getTitleModel } from "@/lib/ai/providers";
import { getTextFromMessage } from "@/lib/utils";

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

export async function saveChatModelAsCookie(model: string) {
  const cookieStore = await cookies();
  cookieStore.set("chat-model", model);
}

export async function generateTitleFromUserMessage({
  message,
}: {
  message: UIMessage;
}) {
  const { text: title } = await generateText({
    model: getTitleModel(),
    system: titlePrompt,
    prompt: getTextFromMessage(message),
  });

  return title;
}

export async function deleteTrailingMessages({ id }: { id: string }) {
  // TODO: Implement via FastAPI if needed
  console.log("deleteTrailingMessages called for:", id);
}

export async function updateChatVisibility({
  chatId,
  visibility,
}: {
  chatId: string;
  visibility: VisibilityType;
}) {
  const session = await auth();

  if (!session?.user) {
    throw new Error("Unauthorized");
  }

  try {
    // Proxy to FastAPI
    const response = await fetch(`${FASTAPI_URL}/api/chat/${chatId}/visibility`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        "X-User-Id": session.user.id,
        Authorization: session.user.accessToken
          ? `Bearer ${session.user.accessToken}`
          : "",
      },
      body: JSON.stringify({ visibility }),
    });

    if (!response.ok) {
      console.error("Update visibility error:", await response.text());
      // Don't throw - just log the error
    }
  } catch (error) {
    console.error("Update visibility error:", error);
    // Don't throw - gracefully handle
  }
}

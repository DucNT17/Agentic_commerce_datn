import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { auth } from "@/app/(auth)/auth";
import { Chat } from "@/components/chat";
import { DataStreamHandler } from "@/components/data-stream-handler";
import { DEFAULT_CHAT_MODEL } from "@/lib/ai/models";

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

// Fetch chat from FastAPI
async function getChatFromFastAPI(
  id: string,
  userId: string,
  accessToken?: string
) {
  try {
    // console.log("[DEBUG getChatFromFastAPI] Fetching chat:", id);
    // console.log("[DEBUG getChatFromFastAPI] userId:", userId);
    // console.log("[DEBUG getChatFromFastAPI] accessToken exists:", !!accessToken);
    // console.log("[DEBUG getChatFromFastAPI] FASTAPI_URL:", FASTAPI_URL);

    const response = await fetch(`${FASTAPI_URL}/api/chat/${id}`, {
      method: "GET",
      headers: {
        "X-User-Id": userId,
        Authorization: accessToken ? `Bearer ${accessToken}` : "",
      },
      cache: "no-store",
    });

    // console.log("[DEBUG getChatFromFastAPI] Response status:", response.status);

    if (!response.ok) {
      const errorText = await response.text();
      console.error("[DEBUG getChatFromFastAPI] Error response:", errorText);
      return null;
    }

    return await response.json();
  } catch (error) {
    console.error("Failed to fetch chat:", error);
    return null;
  }
}

export default function Page(props: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<div className="flex h-dvh" />}>
      <ChatPage params={props.params} />
    </Suspense>
  );
}

async function ChatPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;

  const session = await auth();

  if (!session) {
    redirect("/login");
  }

  // Try to fetch chat from FastAPI
  const chat = await getChatFromFastAPI(
    id,
    session.user.id,
    session.user.accessToken
  );

  // If chat not found, redirect to home (it might be a new chat)
  if (!chat) {
    redirect("/");
  }

  // Convert messages to UI format
  const uiMessages = (chat.messages || []).map((m: any) => {
    // Handle parts - it could be array (old format) or dict (new format with product_list/final_report)
    let messageParts = [{ type: "text", text: m.content }];
    if (Array.isArray(m.parts)) {
      messageParts = m.parts;
    }
    // If parts is a dict (contains product_list/final_report), we still use text format for display

    return {
      id: m.id,
      role: m.role,
      content: m.content,
      parts: messageParts,
      createdAt: new Date(m.created_at),
    };
  });

  const cookieStore = await cookies();
  const chatModelFromCookie = cookieStore.get("chat-model");

  const chatModel = chatModelFromCookie?.value || DEFAULT_CHAT_MODEL;
  const visibility = chat.visibility || "private";
  const isReadonly = session?.user?.id !== chat.user_id;

  return (
    <>
      <Chat
        autoResume={false}
        id={chat.id}
        initialChatModel={chatModel}
        initialMessages={uiMessages}
        initialVisibilityType={visibility}
        isReadonly={isReadonly}
      />
      <DataStreamHandler />
    </>
  );
}

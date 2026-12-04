import type { UseChatHelpers } from "@ai-sdk/react";
import equal from "fast-deep-equal";
import { ArrowDownIcon, FileTextIcon } from "lucide-react";
import { memo } from "react";
import { initialArtifactData, useArtifact } from "@/hooks/use-artifact";
import { useMessages } from "@/hooks/use-messages";
import type { Vote } from "@/lib/db/schema";
import type { ChatMessage } from "@/lib/types";
import { AgentActivityTimeline } from "./agent-activity";
import { CommerceResults } from "./commerce-results";
import { useDataStream } from "./data-stream-provider";
import { Greeting } from "./greeting";
import { PreviewMessage, ThinkingMessage } from "./message";

type MessagesProps = {
  addToolApprovalResponse: UseChatHelpers<ChatMessage>["addToolApprovalResponse"];
  chatId: string;
  status: UseChatHelpers<ChatMessage>["status"];
  votes: Vote[] | undefined;
  messages: ChatMessage[];
  setMessages: UseChatHelpers<ChatMessage>["setMessages"];
  regenerate: UseChatHelpers<ChatMessage>["regenerate"];
  isReadonly: boolean;
  isArtifactVisible: boolean;
  selectedModelId: string;
};

function PureMessages({
  addToolApprovalResponse,
  chatId,
  status,
  votes,
  messages,
  setMessages,
  regenerate,
  isReadonly,
  selectedModelId: _selectedModelId,
}: MessagesProps) {
  const {
    containerRef: messagesContainerRef,
    endRef: messagesEndRef,
    isAtBottom,
    scrollToBottom,
    hasSentMessage,
  } = useMessages({
    status,
  });

  const { agentStatus, activitySteps, latestArtifact, latestProducts } =
    useDataStream();
  const { setArtifact } = useArtifact();

  const isWorking = status === "submitted" || status === "streaming";
  const lastMessage = messages.at(-1);
  const lastAssistantIndex =
    lastMessage?.role === "assistant" ? messages.length - 1 : -1;
  const hasAssistantTextStarted =
    lastMessage?.role === "assistant" &&
    Boolean(
      lastMessage.parts?.some(
        (part) =>
          part.type === "text" &&
          "text" in part &&
          typeof part.text === "string" &&
          part.text.trim().length > 0
      )
    );

  const showThinkingStatus =
    (status === "submitted" ||
      (status === "streaming" && !hasAssistantTextStarted)) &&
    !messages.some((msg) =>
      msg.parts?.some(
        (part) => "state" in part && part.state === "approval-responded"
      )
    );

  return (
    <div className="relative flex-1">
      <div
        className="absolute inset-0 touch-pan-y overflow-y-auto"
        ref={messagesContainerRef}
      >
        <div className="mx-auto flex min-w-0 max-w-4xl flex-col gap-4 px-2 py-4 md:gap-6 md:px-4">
          {messages.length === 0 && <Greeting />}

          {messages.map((message, index) => (
            <div className="flex flex-col gap-3" key={message.id}>
              {index === lastAssistantIndex && activitySteps.length > 0 && (
                <div className="pl-0 md:pl-11">
                  <AgentActivityTimeline
                    fallbackLabel={agentStatus?.label}
                    isRunning={isWorking}
                    steps={activitySteps}
                  />
                </div>
              )}

              <PreviewMessage
                addToolApprovalResponse={addToolApprovalResponse}
                chatId={chatId}
                isLoading={
                  status === "streaming" && messages.length - 1 === index
                }
                isReadonly={isReadonly}
                message={message}
                regenerate={regenerate}
                requiresScrollPadding={
                  hasSentMessage && index === messages.length - 1
                }
                setMessages={setMessages}
                vote={
                  votes
                    ? votes.find((vote) => vote.messageId === message.id)
                    : undefined
                }
              />
            </div>
          ))}

          {lastAssistantIndex === -1 &&
            (activitySteps.length > 0 || showThinkingStatus) && (
              <div className="flex flex-col gap-3">
                {activitySteps.length > 0 ? (
                  <div className="pl-0 md:pl-11">
                    <AgentActivityTimeline
                      fallbackLabel={agentStatus?.label}
                      isRunning={isWorking}
                      steps={activitySteps}
                    />
                  </div>
                ) : (
                  <ThinkingMessage label={agentStatus?.label} />
                )}
              </div>
            )}

          {status === "ready" && latestProducts && (
            <div className="pl-0 md:pl-11">
              <CommerceResults data={latestProducts} />
            </div>
          )}

          {status === "ready" && latestArtifact && (
            <div className="flex justify-start pl-11">
              <button
                className="inline-flex items-center gap-2 rounded-lg border bg-card px-3 py-2 text-left text-sm shadow-xs transition-colors hover:bg-muted"
                onClick={() => {
                  setArtifact({
                    ...initialArtifactData,
                    documentId: latestArtifact.id,
                    title: latestArtifact.title,
                    kind: "text",
                    isVisible: true,
                    status: "idle",
                  });
                }}
                type="button"
              >
                <FileTextIcon className="size-4 shrink-0 text-primary" />
                <span className="font-medium">{latestArtifact.title}</span>
                <span className="text-muted-foreground text-xs">
                  Mở chế độ xem báo cáo
                </span>
              </button>
            </div>
          )}

          <div
            className="min-h-[24px] min-w-[24px] shrink-0"
            ref={messagesEndRef}
          />
        </div>
      </div>

      <button
        aria-label="Scroll to bottom"
        className={`-translate-x-1/2 absolute bottom-4 left-1/2 z-10 rounded-full border bg-background p-2 shadow-lg transition-all hover:bg-muted ${
          isAtBottom
            ? "pointer-events-none scale-0 opacity-0"
            : "pointer-events-auto scale-100 opacity-100"
        }`}
        onClick={() => scrollToBottom("smooth")}
        type="button"
      >
        <ArrowDownIcon className="size-4" />
      </button>
    </div>
  );
}

export const Messages = memo(PureMessages, (prevProps, nextProps) => {
  if (prevProps.isArtifactVisible && nextProps.isArtifactVisible) {
    return true;
  }

  if (prevProps.status !== nextProps.status) {
    return false;
  }
  if (prevProps.selectedModelId !== nextProps.selectedModelId) {
    return false;
  }
  if (prevProps.messages.length !== nextProps.messages.length) {
    return false;
  }
  if (!equal(prevProps.messages, nextProps.messages)) {
    return false;
  }
  if (!equal(prevProps.votes, nextProps.votes)) {
    return false;
  }

  return false;
});

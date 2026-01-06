import { tool, type UIMessageStreamWriter } from "ai";
import type { Session } from "next-auth";
import { z } from "zod";
import type { ChatMessage } from "@/lib/types";

type RequestSuggestionsProps = {
  session: Session;
  dataStream: UIMessageStreamWriter<ChatMessage>;
};

// Stub tool - suggestions are handled by FastAPI backend
export const requestSuggestions = ({
  session,
  dataStream,
}: RequestSuggestionsProps) =>
  tool({
    description:
      "Request writing suggestions for an existing document artifact.",
    inputSchema: z.object({
      documentId: z
        .string()
        .describe("The UUID of an existing document artifact"),
    }),
    execute: async ({ documentId }) => {
      // Suggestions handled by backend - return stub response
      return {
        id: documentId,
        title: "Document",
        kind: "text",
        message: "Suggestions are handled by the backend.",
      };
    },
  });

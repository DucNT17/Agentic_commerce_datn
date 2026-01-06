// All database operations are handled by FastAPI backend

// ArtifactKind type - matching artifact definitions
export type ArtifactKind = "text" | "code" | "image" | "sheet";

// Vote type used by frontend components
export type Vote = {
    chatId: string;
    messageId: string;
    isUpvoted: boolean;
};

// Chat type for history
export type Chat = {
    id: string;
    createdAt: Date;
    title: string;
    userId: string;
    visibility: "public" | "private";
};

// Message type
export type DBMessage = {
    id: string;
    chatId: string;
    role: string;
    parts: any;
    attachments: any[];
    createdAt: Date;
};

// Document type
export type Document = {
    id: string;
    createdAt: Date;
    title: string;
    content: string | null;
    kind: ArtifactKind;
    userId: string;
};

// Suggestion type
export type Suggestion = {
    id: string;
    documentId: string;
    documentCreatedAt: Date;
    originalText: string;
    suggestedText: string;
    description: string | null;
    isResolved: boolean;
    userId: string;
    createdAt: Date;
};

// User type
export type User = {
    id: string;
    email: string;
    password: string | null;
};

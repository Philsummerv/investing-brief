/** Response body of POST /api/chat. */
export type ChatApiResponse = { reply: string; disclaimer: string } | { error: string };

export const MAX_CHAT_MESSAGE_LENGTH = 2000;

import type { Metadata } from "next";
import { ChatClient, type ChatMessage } from "@/app/chat/chat-client";
import { DisclaimerBanner } from "@/components/disclaimer";
import { PageHeader } from "@/components/ui";
import { loadProfile } from "@/lib/data";
import { localDate } from "@/lib/dates";
import { chatPrefill } from "@/lib/glossary";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Chat" };

export default async function ChatPage({ searchParams }: PageProps<"/chat">) {
  const { supabase, user } = await requireUser("/chat");
  // Story 11.2 "Ask in chat": the question is typed into the box, never sent automatically.
  const prefill = chatPrefill((await searchParams).q);
  const profile = await loadProfile(supabase, user.id);

  // The chat service keys conversations by (user, channel, started_on). Its date may be the
  // user's local date or the server's UTC date, so accept either.
  const candidates = [...new Set([localDate(profile?.timezone), localDate("UTC")])];
  const { data: conversations } = await supabase
    .from("conversations")
    .select("id,started_on")
    .eq("user_id", user.id)
    .eq("channel", "web")
    .in("started_on", candidates)
    .order("created_at", { ascending: false })
    .limit(1);

  let messages: ChatMessage[] = [];
  const conversation = conversations?.[0];
  if (conversation) {
    const { data } = await supabase
      .from("messages")
      .select("id,role,content,created_at")
      .eq("conversation_id", conversation.id)
      .order("created_at", { ascending: true })
      .limit(200);
    messages = (data ?? []).map((m) => ({ id: m.id, role: m.role, content: m.content }));
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col">
      <PageHeader
        title="Chat"
        description="Ask about today's brief, a company in the news, or an investing concept. Answers explain; they don't tell you what to buy or sell."
      />
      <DisclaimerBanner className="sticky top-0 z-10 mb-4" />
      <ChatClient initialMessages={messages} initialInput={prefill} />
    </div>
  );
}

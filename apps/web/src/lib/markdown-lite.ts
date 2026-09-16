// Minimal Markdown subset for chat replies: paragraphs, "-"/"*"/"1." lists, "#" headings,
// **bold**, *italic*, `code`, [text](https://…) and bare http(s) URLs.
// Produces plain data rendered as React elements — never HTML strings.

export type Inline =
  | { type: "text"; value: string }
  | { type: "bold"; value: string }
  | { type: "italic"; value: string }
  | { type: "code"; value: string }
  | { type: "link"; text: string; href: string };

export type Block =
  | { type: "paragraph"; lines: Inline[][] }
  | { type: "heading"; content: Inline[] }
  | { type: "list"; ordered: boolean; items: Inline[][] };

const INLINE_RE =
  /\*\*([^*\n]+)\*\*|`([^`\n]+)`|\[([^\]\n]+)\]\((https?:\/\/[^)\s]+)\)|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"])|\*([^*\s][^*\n]*?)\*/g;

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE_RE)) {
    const index = m.index ?? 0;
    if (index > last) out.push({ type: "text", value: text.slice(last, index) });
    if (m[1] !== undefined) out.push({ type: "bold", value: m[1] });
    else if (m[2] !== undefined) out.push({ type: "code", value: m[2] });
    else if (m[3] !== undefined) out.push({ type: "link", text: m[3], href: m[4] });
    else if (m[5] !== undefined) out.push({ type: "link", text: m[5], href: m[5] });
    else if (m[6] !== undefined) out.push({ type: "italic", value: m[6] });
    last = index + m[0].length;
  }
  if (last < text.length) out.push({ type: "text", value: text.slice(last) });
  return out;
}

const BULLET_RE = /^\s*[-*•]\s+(.*)$/;
const ORDERED_RE = /^\s*\d+[.)]\s+(.*)$/;
const HEADING_RE = /^\s*#{1,6}\s+(.*)$/;

export function parseMarkdownLite(text: string): Block[] {
  const blocks: Block[] = [];
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  let paragraph: Inline[][] = [];

  const flushParagraph = () => {
    if (paragraph.length > 0) blocks.push({ type: "paragraph", lines: paragraph });
    paragraph = [];
  };

  for (const line of lines) {
    if (!line.trim()) {
      flushParagraph();
      continue;
    }
    const heading = line.match(HEADING_RE);
    const bullet = line.match(BULLET_RE);
    const ordered = bullet ? null : line.match(ORDERED_RE);

    if (heading) {
      flushParagraph();
      blocks.push({ type: "heading", content: parseInline(heading[1]) });
    } else if (bullet || ordered) {
      flushParagraph();
      const isOrdered = Boolean(ordered);
      const content = parseInline((bullet ?? ordered)![1]);
      const prev = blocks[blocks.length - 1];
      if (prev?.type === "list" && prev.ordered === isOrdered) prev.items.push(content);
      else blocks.push({ type: "list", ordered: isOrdered, items: [content] });
    } else {
      paragraph.push(parseInline(line.trim()));
    }
  }
  flushParagraph();
  return blocks;
}

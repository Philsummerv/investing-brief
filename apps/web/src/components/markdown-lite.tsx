import { Fragment } from "react";
import { safeUrl } from "@/lib/brief";
import { parseMarkdownLite, type Inline } from "@/lib/markdown-lite";

function InlineContent({ parts }: { parts: Inline[] }) {
  return (
    <>
      {parts.map((part, i) => {
        switch (part.type) {
          case "bold":
            return <strong key={i}>{part.value}</strong>;
          case "italic":
            return <em key={i}>{part.value}</em>;
          case "code":
            return (
              <code key={i} className="rounded bg-stone-200/70 px-1 font-mono text-[0.85em]">
                {part.value}
              </code>
            );
          case "link": {
            const href = safeUrl(part.href);
            return href ? (
              <a key={i} href={href} target="_blank" rel="noopener noreferrer nofollow" className="underline underline-offset-2">
                {part.text}
              </a>
            ) : (
              <Fragment key={i}>{part.text}</Fragment>
            );
          }
          default:
            return <Fragment key={i}>{part.value}</Fragment>;
        }
      })}
    </>
  );
}

/** Renders the light Markdown used in chat replies as React elements (no raw HTML). */
export function MarkdownLite({ text }: { text: string }) {
  return (
    <div className="space-y-2">
      {parseMarkdownLite(text).map((block, i) => {
        if (block.type === "heading") {
          return (
            <p key={i} className="font-semibold">
              <InlineContent parts={block.content} />
            </p>
          );
        }
        if (block.type === "list") {
          const ListTag = block.ordered ? "ol" : "ul";
          return (
            <ListTag key={i} className={`${block.ordered ? "list-decimal" : "list-disc"} space-y-1 pl-5`}>
              {block.items.map((item, j) => (
                <li key={j}>
                  <InlineContent parts={item} />
                </li>
              ))}
            </ListTag>
          );
        }
        return (
          <p key={i}>
            {block.lines.map((line, j) => (
              <Fragment key={j}>
                {j > 0 ? <br /> : null}
                <InlineContent parts={line} />
              </Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}

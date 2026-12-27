"use client";

import { Fragment, memo, type ReactNode } from "react";

interface SafeMarkdownProps {
  content: string;
  isStreaming?: boolean;
}

function sanitizeHref(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (trimmed.startsWith("/") && !trimmed.startsWith("//")) return trimmed;
  try {
    const parsed = new URL(trimmed);
    if (
      parsed.protocol === "https:" ||
      parsed.protocol === "http:" ||
      parsed.protocol === "mailto:"
    ) {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

/**
 * Streaming-safe inline Markdown parser emitting pure React elements.
 * Never uses dangerouslySetInnerHTML or arbitrary HTML injection.
 */
function renderInline(text: string, isStreaming: boolean, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let i = 0;
  let tokenIdx = 0;

  const pushText = (chunk: string) => {
    if (chunk) nodes.push(<Fragment key={`${keyPrefix}-t-${tokenIdx++}`}>{chunk}</Fragment>);
  };

  while (i < text.length) {
    // 1. Inline code: `code`
    if (text[i] === "`") {
      const close = text.indexOf("`", i + 1);
      if (close !== -1) {
        nodes.push(
          <code
            key={`${keyPrefix}-c-${tokenIdx++}`}
            className="rounded-md border border-white/10 bg-black/45 px-1.5 py-0.5 font-mono text-[0.85em] text-[#FF8A3D]"
          >
            {text.slice(i + 1, close)}
          </code>
        );
        i = close + 1;
        continue;
      }
      if (isStreaming) {
        nodes.push(
          <code
            key={`${keyPrefix}-c-${tokenIdx++}`}
            className="rounded-md border border-white/10 bg-black/45 px-1.5 py-0.5 font-mono text-[0.85em] text-[#FF8A3D]"
          >
            {text.slice(i + 1)}
          </code>
        );
        break;
      }
    }

    // 2. Link: [label](url)
    if (text[i] === "[") {
      const mid = text.indexOf("](", i + 1);
      if (mid !== -1) {
        const close = text.indexOf(")", mid + 2);
        if (close !== -1) {
          const label = text.slice(i + 1, mid);
          const rawUrl = text.slice(mid + 2, close);
          const safeHref = sanitizeHref(rawUrl);
          if (safeHref) {
            const isExternal = /^https?:\/\//i.test(safeHref);
            nodes.push(
              <a
                key={`${keyPrefix}-a-${tokenIdx++}`}
                href={safeHref}
                target={isExternal ? "_blank" : undefined}
                rel={isExternal ? "noopener noreferrer" : undefined}
                className="font-medium text-[#FF8A3D] underline decoration-[#FF6B24]/50 underline-offset-2 transition hover:text-white hover:decoration-[#FF8A3D]"
              >
                {renderInline(label, false, `${keyPrefix}-al-${tokenIdx}`)}
              </a>
            );
          } else {
            pushText(label);
          }
          i = close + 1;
          continue;
        }
        if (isStreaming) {
          pushText(text.slice(i + 1, mid));
          break;
        }
      }
    }

    // 3. Bold+italic: ***text***
    if (text.startsWith("***", i)) {
      const close = text.indexOf("***", i + 3);
      if (close !== -1) {
        nodes.push(
          <strong key={`${keyPrefix}-bi-${tokenIdx++}`} className="font-semibold text-white">
            <em>{renderInline(text.slice(i + 3, close), false, `${keyPrefix}-bi-${tokenIdx}`)}</em>
          </strong>
        );
        i = close + 3;
        continue;
      }
      if (isStreaming) {
        nodes.push(
          <strong key={`${keyPrefix}-bi-${tokenIdx++}`} className="font-semibold text-white">
            <em>{text.slice(i + 3)}</em>
          </strong>
        );
        break;
      }
    }

    // 4. Bold: **text**
    if (text.startsWith("**", i)) {
      const close = text.indexOf("**", i + 2);
      if (close !== -1) {
        nodes.push(
          <strong key={`${keyPrefix}-b-${tokenIdx++}`} className="font-semibold text-white">
            {renderInline(text.slice(i + 2, close), false, `${keyPrefix}-b-${tokenIdx}`)}
          </strong>
        );
        i = close + 2;
        continue;
      }
      if (isStreaming) {
        nodes.push(
          <strong key={`${keyPrefix}-b-${tokenIdx++}`} className="font-semibold text-white">
            {text.slice(i + 2)}
          </strong>
        );
        break;
      }
    }

    // 5. Italic: *text* (only when not followed by whitespace, to spare bullets/multiplication)
    if (text[i] === "*" && text[i + 1] && text[i + 1] !== " " && text[i + 1] !== "*") {
      const close = text.indexOf("*", i + 1);
      if (close !== -1 && text[close - 1] !== " ") {
        nodes.push(
          <em key={`${keyPrefix}-i-${tokenIdx++}`} className="italic text-[#F2ECED]">
            {renderInline(text.slice(i + 1, close), false, `${keyPrefix}-i-${tokenIdx}`)}
          </em>
        );
        i = close + 1;
        continue;
      }
    }

    // 6. Plain character run up to the next special marker
    let next = i + 1;
    while (
      next < text.length &&
      text[next] !== "`" &&
      text[next] !== "[" &&
      text[next] !== "*"
    ) {
      next++;
    }
    pushText(text.slice(i, next));
    i = next;
  }

  return nodes;
}

interface ListItemNode {
  ordered: boolean;
  text: string;
  children: ListItemNode[];
}

function parseListBlock(
  lines: string[],
  startIndex: number
): { items: ListItemNode[]; nextIndex: number; rootOrdered: boolean } {
  const flat: Array<{ indent: number; ordered: boolean; text: string }> = [];
  let i = startIndex;

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) break;
    const ulMatch = /^(\s*)[-*+]\s+(.*)$/.exec(line);
    const olMatch = /^(\s*)\d+[.)]\s+(.*)$/.exec(line);
    if (ulMatch) {
      flat.push({ indent: ulMatch[1].length, ordered: false, text: ulMatch[2] });
      i++;
      continue;
    }
    if (olMatch) {
      flat.push({ indent: olMatch[1].length, ordered: true, text: olMatch[2] });
      i++;
      continue;
    }
    break;
  }

  const rootItems: ListItemNode[] = [];
  const stack: Array<{ indent: number; node: ListItemNode }> = [];

  for (const entry of flat) {
    const node: ListItemNode = {
      ordered: entry.ordered,
      text: entry.text,
      children: [],
    };
    while (stack.length > 0 && stack[stack.length - 1].indent >= entry.indent) {
      stack.pop();
    }
    if (stack.length === 0) {
      rootItems.push(node);
    } else {
      stack[stack.length - 1].node.children.push(node);
    }
    stack.push({ indent: entry.indent, node });
  }

  return {
    items: rootItems,
    nextIndex: i,
    rootOrdered: rootItems[0]?.ordered ?? false,
  };
}

function renderListItems(
  items: ListItemNode[],
  ordered: boolean,
  isStreaming: boolean,
  keyPrefix: string
): ReactNode {
  const ListTag = ordered ? "ol" : "ul";
  const listClass = ordered
    ? "my-2 list-decimal space-y-1.5 pl-5 marker:font-semibold marker:text-[#FF8A3D]"
    : "my-2 list-disc space-y-1.5 pl-5 marker:text-[#FF8A3D]";

  return (
    <ListTag key={keyPrefix} className={listClass}>
      {items.map((item, idx) => (
        <li key={`${keyPrefix}-li-${idx}`} className="pl-0.5 leading-relaxed text-[#E6E0E2]">
          {renderInline(item.text, isStreaming, `${keyPrefix}-li-${idx}`)}
          {item.children.length > 0 &&
            renderListItems(
              item.children,
              item.children[0].ordered,
              isStreaming,
              `${keyPrefix}-sub-${idx}`
            )}
        </li>
      ))}
    </ListTag>
  );
}

function SafeMarkdownBase({ content, isStreaming = false }: SafeMarkdownProps) {
  const normalized = content.replace(/\r\n/g, "\n");
  const lines = normalized.split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Skip blank lines between blocks
    if (!line.trim()) {
      i++;
      continue;
    }

    // Fenced code block: ```lang
    const fenceMatch = /^```([\w-]*)\s*$/.exec(line.trim());
    if (fenceMatch) {
      const lang = fenceMatch[1];
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !/^```\s*$/.test(lines[i].trim())) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++; // consume closing fence
      blocks.push(
        <div
          key={`code-${i}`}
          className="my-2.5 overflow-hidden rounded-xl border border-white/10 bg-[#090808]/90"
        >
          {lang && (
            <div className="border-b border-white/[0.06] bg-white/[0.03] px-3 py-1 font-mono text-[10px] tracking-wider text-[#81787B] uppercase">
              {lang}
            </div>
          )}
          <pre className="workspace-scroll overflow-x-auto p-3 font-mono text-xs leading-relaxed text-[#F0EAEB]">
            <code>{codeLines.join("\n")}</code>
          </pre>
        </div>
      );
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})\s*$/.test(line.trim())) {
      blocks.push(
        <hr key={`hr-${i}`} className="my-3 border-white/[0.08]" />
      );
      i++;
      continue;
    }

    // Heading (#, ##, ###)
    const headingMatch = /^(#{1,3})\s+(.*)$/.exec(line.trim());
    if (headingMatch) {
      const level = headingMatch[1].length;
      const headingText = headingMatch[2].replace(/\s+#+$/, "");
      if (level === 1) {
        blocks.push(
          <h3
            key={`h1-${i}`}
            className="font-heading mt-3 mb-1.5 text-lg font-bold tracking-tight text-white first:mt-0"
          >
            {renderInline(headingText, isStreaming, `h1-${i}`)}
          </h3>
        );
      } else if (level === 2) {
        blocks.push(
          <h4
            key={`h2-${i}`}
            className="font-heading mt-3 mb-1.5 text-base font-bold text-[#FFE3D0] first:mt-0"
          >
            {renderInline(headingText, isStreaming, `h2-${i}`)}
          </h4>
        );
      } else {
        blocks.push(
          <h5
            key={`h3-${i}`}
            className="font-heading mt-2.5 mb-1 text-sm font-semibold text-[#D6A45B] first:mt-0"
          >
            {renderInline(headingText, isStreaming, `h3-${i}`)}
          </h5>
        );
      }
      i++;
      continue;
    }

    // Blockquote
    if (/^\s*>\s?/.test(line)) {
      const quoteLines: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ""));
        i++;
      }
      blocks.push(
        <blockquote
          key={`bq-${i}`}
          className="my-2.5 rounded-r-xl border-l-2 border-[#D6A45B]/70 bg-[#D6A45B]/[0.06] py-2 pr-3 pl-3.5 text-[13px] leading-relaxed text-[#EED5AC]"
        >
          {renderInline(quoteLines.join(" "), isStreaming, `bq-${i}`)}
        </blockquote>
      );
      continue;
    }

    // List (unordered or ordered, supports nesting)
    if (/^\s*[-*+]\s+/.test(line) || /^\s*\d+[.)]\s+/.test(line)) {
      const { items, nextIndex, rootOrdered } = parseListBlock(lines, i);
      blocks.push(renderListItems(items, rootOrdered, isStreaming, `list-${i}`));
      i = nextIndex;
      continue;
    }

    // Paragraph (collect consecutive plain lines)
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^```/.test(lines[i].trim()) &&
      !/^#{1,3}\s+/.test(lines[i].trim()) &&
      !/^\s*>\s?/.test(lines[i]) &&
      !/^\s*[-*+]\s+/.test(lines[i]) &&
      !/^\s*\d+[.)]\s+/.test(lines[i]) &&
      !/^(-{3,}|\*{3,}|_{3,})\s*$/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i]);
      i++;
    }
    blocks.push(
      <p key={`p-${i}`} className="my-2 leading-relaxed text-[#E6E0E2] first:mt-0 last:mb-0">
        {paraLines.map((pLine, pIdx) => (
          <Fragment key={`pl-${i}-${pIdx}`}>
            {pIdx > 0 && <br />}
            {renderInline(pLine, isStreaming, `p-${i}-${pIdx}`)}
          </Fragment>
        ))}
      </p>
    );
  }

  return <div className="space-y-1 text-sm break-words">{blocks}</div>;
}

export const SafeMarkdown = memo(SafeMarkdownBase);

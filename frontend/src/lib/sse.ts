export type BackendSSEEventType =
  | "conversation_started"
  | "assistant_delta"
  | "tool_call_started"
  | "tool_call_completed"
  | "tool_call_failed"
  | "clarification_required"
  | "confirmation_required"
  | "order_placed"
  | "assistant_completed"
  | "error";

export interface ParsedSSEEvent {
  event: BackendSSEEventType | string;
  data: Record<string, unknown>;
}

/**
 * Incrementally parse a `text/event-stream` response body.
 * Handles split chunks across TCP boundaries, CRLF line endings, and safely
 * skips malformed event frames without crashing the UI stream loop.
 */
export async function readSSEStream(
  stream: ReadableStream<Uint8Array>,
  onEvent: (event: ParsedSSEEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const reader = stream.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      if (signal?.aborted) break;
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        emitBlock(block, onEvent);
        boundary = buffer.indexOf("\n\n");
      }
    }

    buffer += decoder.decode();
    if (buffer.trim()) {
      emitBlock(buffer, onEvent);
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {
      // Stream may already be cancelled/closed.
    }
  }
}

function emitBlock(
  rawBlock: string,
  onEvent: (event: ParsedSSEEvent) => void
): void {
  const lines = rawBlock.split("\n");
  let eventName = "message";
  const dataParts: string[] = [];

  for (const line of lines) {
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataParts.push(line.slice(5).trimStart());
    }
  }

  if (dataParts.length === 0) return;

  try {
    const parsed = JSON.parse(dataParts.join("\n")) as unknown;
    const data =
      parsed && typeof parsed === "object" && !Array.isArray(parsed)
        ? (parsed as Record<string, unknown>)
        : { value: parsed };
    onEvent({ event: eventName, data });
  } catch {
    // Ignore malformed JSON frames cleanly instead of aborting the whole chat.
  }
}

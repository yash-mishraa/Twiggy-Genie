import { SSEFrame } from "./types";

/**
 * Parse a chunked SSE buffer into complete events and leftover incomplete text.
 */
export function parseSSEBuffer(buffer: string): {
  events: SSEFrame[];
  remainder: string;
} {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const remainder = blocks.pop() ?? "";
  const events: SSEFrame[] = [];

  for (const block of blocks) {
    if (!block.trim()) continue;
    let eventName = "message";
    const dataLines: string[] = [];

    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (dataLines.length > 0) {
      try {
        const parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
        events.push({ event: eventName, data: parsed });
      } catch {
        // Ignore malformed JSON frames cleanly
      }
    }
  }

  return { events, remainder };
}

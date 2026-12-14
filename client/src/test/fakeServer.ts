import { vi } from "vitest";

/** What the fake server was asked. */
export interface Call {
  method: string;
  url: string;
  body: unknown;
  headers: Record<string, string>;
}

/** A fixed answer, or one worked out from the call. */
type Answer = unknown | ((call: Call) => unknown);

/** An answer with a status other than 200. */
export class Refusal {
  readonly status: number;
  readonly detail: string;

  /** Takes the HTTP status and the error code the real server would send. */
  constructor(status: number, detail: string) {
    this.status = status;
    this.detail = detail;
  }
}

/** Replaces fetch: answers by "METHOD /path" (without the query) and records every call. */
export function fakeServer(answers: Record<string, Answer>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const call: Call = {
      method: init.method ?? "GET",
      url,
      body: init.body ? JSON.parse(init.body as string) : undefined,
      headers: init.headers as Record<string, string>,
    };
    calls.push(call);
    const answer = answers[`${call.method} ${url.split("?")[0]}`] ?? new Refusal(404, "not_found");
    const body = typeof answer === "function" ? answer(call) : answer;
    return body instanceof Refusal
      ? new Response(JSON.stringify({ detail: body.detail }), { status: body.status })
      : new Response(JSON.stringify(body), { status: 200 });
  });
  return calls;
}

// Fitness functions for the public HTTP surface: the protections that keep the free demo
// from being abused must hold in production, where DEV_MODE is never set.
// Workers AI and the rate limiter are faked, so these tests spend no neurons.
import { describe, expect, it, vi } from "vitest";
import { handle, type WorkerEnv } from "../src/index";

const SITE = "https://yoyito3d1.github.io";

function fakeEnv({ allowed = true, devMode }: { allowed?: boolean; devMode?: string } = {}) {
  const run = vi.fn(async (model: string) =>
    model.includes("bge-m3")
      ? { data: [Array.from({ length: 1024 }, (_, i) => Math.sin(i))] } // same size as the real bge-m3 vectors
      : { choices: [{ message: { content: "Jon works at Parrot Partners [1]." } }], usage: null },
  );
  const limit = vi.fn(async () => ({ success: allowed }));
  const env: WorkerEnv = {
    // Ai is a large abstract class; the Worker only ever calls run(), so that is all we fake.
    AI: { run } as unknown as Ai,
    ASK_LIMITER: { limit },
    ALLOWED_ORIGINS: `${SITE},http://localhost:8000,http://127.0.0.1:8000`,
    EMBEDDING_MODEL: "@cf/baai/bge-m3",
    GENERATION_MODEL: "@cf/google/gemma-4-26b-a4b-it",
    PERSON_NAME: "Jon",
    DEV_MODE: devMode,
  };
  return { env, run, limit };
}

function post(path: string, body: unknown, origin: string | null = SITE): Request {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (origin) headers.set("Origin", origin);
  return new Request(`https://rag-portfolio.example.workers.dev${path}`, { method: "POST", headers, body: JSON.stringify(body) });
}

describe("production boundary (no DEV_MODE)", () => {
  it("does not expose the ingest-only /api/embed endpoint", async () => {
    const { env, run } = fakeEnv();
    const response = await handle(post("/api/embed", { texts: ["hello"] }), env);
    expect(response.status).toBe(404);
    expect(run).not.toHaveBeenCalled();
  });

  it("rate-limits /api/ask per visitor before spending any AI quota", async () => {
    const { env, run, limit } = fakeEnv({ allowed: false });
    const request = post("/api/ask", { question: "Where does Jon work?" });
    request.headers.set("CF-Connecting-IP", "203.0.113.7");
    const response = await handle(request, env);
    expect(response.status).toBe(429);
    expect(limit).toHaveBeenCalledWith({ key: "203.0.113.7" });
    expect(run).not.toHaveBeenCalled();
  });

  it("refuses browsers on other sites (CORS allowlist)", async () => {
    const { env, run } = fakeEnv();
    const response = await handle(post("/api/ask", { question: "hi" }, "https://evil.example"), env);
    expect(response.status).toBe(403);
    expect(response.headers.get("Access-Control-Allow-Origin")).toBeNull();
    expect(run).not.toHaveBeenCalled();
  });

  it("caps question length at 300 characters", async () => {
    const { env, run } = fakeEnv();
    const response = await handle(post("/api/ask", { question: "x".repeat(301) }), env);
    expect(response.status).toBe(400);
    expect(run).not.toHaveBeenCalled();
  });

  it("answers an allowed question with the full trace and the site's CORS header", async () => {
    const { env } = fakeEnv();
    const response = await handle(post("/api/ask", { question: "Where does Jon work?" }), env);
    expect(response.status).toBe(200);
    expect(response.headers.get("Access-Control-Allow-Origin")).toBe(SITE);
    const trace = (await response.json()) as { generation: { answer: string }; retrieval: { hits: unknown[] } };
    expect(trace.generation.answer).toContain("Parrot Partners");
    expect(trace.retrieval.hits.length).toBeGreaterThan(0);
  });

  it("hides internal errors behind a generic message", async () => {
    const { env, run } = fakeEnv();
    run.mockRejectedValueOnce(new Error("AiError: 4006: daily free allocation exceeded, account 2bea…"));
    const response = await handle(post("/api/ask", { question: "Where does Jon work?" }), env);
    expect(response.status).toBe(500);
    expect(await response.text()).not.toContain("account");
  });
});

describe("local development (DEV_MODE=true from .dev.vars)", () => {
  it("opens /api/embed for the ingest script", async () => {
    const { env } = fakeEnv({ devMode: "true" });
    const response = await handle(post("/api/embed", { texts: ["hello"] }, null), env);
    expect(response.status).toBe(200);
  });
});

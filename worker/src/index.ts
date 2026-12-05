import indexData from "./index.json";
import { buildPrompt, project2D, topK, type RagIndex } from "./rag";

const index = indexData as RagIndex;

const TOP_K = 4;
const MAX_QUESTION_LENGTH = 300;
const MAX_EMBED_BATCH = 100; // bge-m3 accepts at most 100 texts per call

// DEV_MODE only exists in .dev.vars (local `wrangler dev`): it opens /api/embed for the ingest script
// and skips the rate limit for the eval script. Neither is possible in production.
interface DevEnv {
  DEV_MODE?: string;
}
// The persona vars come from persona.json and are only used as text, so they are plain strings
// here (the generated Env pins them to one person's values). The model vars keep their literal
// types, which is what types the AI.run() responses.
type PersonaVars = { PERSON_NAME: string; ALLOWED_ORIGINS: string };
export type WorkerEnv = Omit<Env, keyof PersonaVars> & PersonaVars & DevEnv;

export default {
  fetch: (request, env) => handle(request, env),
} satisfies ExportedHandler<WorkerEnv>;

/** The whole HTTP surface. Exported so test/boundary.test.ts can exercise it with a fake env. */
export async function handle(request: Request, env: WorkerEnv): Promise<Response> {
  const origin = request.headers.get("Origin");
  const cors = corsHeaders(origin, env);
  const { pathname } = new URL(request.url);

  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });

  try {
    if (pathname === "/api/index" && request.method === "GET") {
      return json(publicIndex(), 200, cors, "public, max-age=300");
    }
    if (pathname === "/api/ask" && request.method === "POST") {
      if (origin && !cors.has("Access-Control-Allow-Origin")) {
        return json({ error: "Origin not allowed" }, 403, cors);
      }
      return await ask(request, env, cors);
    }
    if (pathname === "/api/embed" && request.method === "POST" && env.DEV_MODE === "true") {
      return await embedForIngest(request, env);
    }
    return json({ error: "Not found" }, 404, cors);
  } catch (error) {
    console.error(JSON.stringify({ message: "request failed", pathname, error: String(error) }));
    return json({ error: "Something went wrong. The free daily AI quota may be used up; try again tomorrow." }, 500, cors);
  }
}

/** The corpus without the 1024-number vectors, for drawing the map before any question is asked. */
function publicIndex() {
  return {
    embeddingModel: index.embeddingModel,
    dimensions: index.dimensions,
    createdAt: index.createdAt,
    chunks: index.chunks.map(({ id, source, heading, text, xy }) => ({ id, source, heading, text, xy })),
  };
}

async function ask(request: Request, env: WorkerEnv, cors: Headers): Promise<Response> {
  const ip = request.headers.get("CF-Connecting-IP") ?? "unknown";
  const { success } = env.DEV_MODE === "true" ? { success: true } : await env.ASK_LIMITER.limit({ key: ip });
  if (!success)return json({ error: "Too many questions. Wait a minute and try again." }, 429, cors);

  const body: unknown = await request.json().catch(() => null);
  const question = typeof body === "object" && body !== null && "question" in body ? String(body.question).trim() : "";
  if (!question) return json({ error: "Send JSON like {\"question\": \"...\"}" }, 400, cors);
  if (question.length > MAX_QUESTION_LENGTH) {
    return json({ error: `Questions are limited to ${MAX_QUESTION_LENGTH} characters.` }, 400, cors);
  }

  // Step 1 — embed the question with the same model used for the chunks.
  let t = Date.now();
  const [queryVector] = await embed(env, [question]);
  const embedMs = Date.now() - t;

  // Step 2 — retrieve: cosine similarity against every chunk, keep the best few.
  t = Date.now();
  const hits = topK(queryVector, index.chunks, TOP_K);
  const retrieveMs = Date.now() - t;

  // Step 3 — augment: paste the retrieved passages into the prompt.
  const prompt = buildPrompt(question, hits, env.PERSON_NAME);

  // Step 4 — generate: the LLM writes an answer from those passages only.
  t = Date.now();
  const completion = await env.AI.run(env.GENERATION_MODEL, {
    messages: [
      { role: "system", content: prompt.system },
      { role: "user", content: prompt.user },
    ],
    max_tokens: 400,
    temperature: 0.2,
    chat_template_kwargs: { enable_thinking: false },
  });
  const generateMs = Date.now() - t;
  const answer = completion.choices[0]?.message?.content ?? "";

  return json(
    {
      question,
      embedding: {
        model: env.EMBEDDING_MODEL,
        dimensions: queryVector.length,
        preview: queryVector.slice(0, 12).map((v) => round(v, 4)),
        xy: project2D(queryVector, index.projection),
        ms: embedMs,
      },
      retrieval: {
        k: TOP_K,
        totalChunks: index.chunks.length,
        hits: hits.map((h) => ({ id: h.chunk.id, score: round(h.score, 4) })),
        ms: retrieveMs,
      },
      prompt,
      generation: { model: env.GENERATION_MODEL, answer, usage: completion.usage ?? null, ms: generateMs },
    },
    200,
    cors,
  );
}

async function embed(env: WorkerEnv, texts: string[]): Promise<number[][]> {
  const result = await env.AI.run(env.EMBEDDING_MODEL, { text: texts });
  if (!("data" in result) || !result.data) throw new Error("Embedding model returned no vectors");
  return result.data;
}

/** Local-only helper so the Python ingest script gets vectors from exactly the same model. */
async function embedForIngest(request: Request, env: WorkerEnv): Promise<Response> {
  const body: unknown = await request.json();
  const texts = typeof body === "object" && body !== null && "texts" in body && Array.isArray(body.texts) ? body.texts : [];
  if (texts.length === 0 || texts.length > MAX_EMBED_BATCH) {
    return json({ error: `Send 1-${MAX_EMBED_BATCH} texts` }, 400, new Headers());
  }
  return json({ model: env.EMBEDDING_MODEL, vectors: await embed(env, texts.map(String)) }, 200, new Headers());
}

function corsHeaders(origin: string | null, env: WorkerEnv): Headers {
  const headers = new Headers({ "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type", Vary: "Origin" });
  const allowed = env.ALLOWED_ORIGINS.split(",").map((o) => o.trim());
  if (origin && allowed.includes(origin)) headers.set("Access-Control-Allow-Origin", origin);
  return headers;
}

function json(data: unknown, status: number, headers: Headers, cacheControl = "no-store"): Response {
  const out = new Headers(headers);
  out.set("Content-Type", "application/json; charset=utf-8");
  out.set("Cache-Control", cacheControl);
  return new Response(JSON.stringify(data), { status, headers: out });
}

function round(value: number, decimals: number): number {
  const f = 10 ** decimals;
  return Math.round(value * f) / f;
}
